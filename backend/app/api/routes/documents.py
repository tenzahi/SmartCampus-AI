from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.dependencies import catalogue_writer
from app.core.exceptions import SmartCampusException
from app.db.models import User
from app.db.session import get_db
from app.schemas.document import (
    DocumentCreate,
    DocumentResponse,
    IndexationSuivi,
)
from app.services.document_pipeline import DocumentPipeline, DocumentPipelineError
from app.services.document_service import DocumentService
from app.services.document_storage import (
    DocumentStorageError,
    delete_document,
    save_document,
)

router = APIRouter(
    prefix="/api/documents",
    tags=["Documents"],
)


def _save_or_400(file: UploadFile) -> tuple[str, int]:
    """Enregistre le fichier ; un fichier invalide renvoie 400 (et non 500)."""
    try:
        return save_document(file)
    except DocumentStorageError as exc:
        raise SmartCampusException(str(exc), status_code=400) from exc


def _safe_delete_file(file_path: str | None) -> None:
    if not file_path:
        return
    try:
        delete_document(file_path)
    except DocumentStorageError:
        # Le fichier restant devra être nettoyé séparément.
        pass


def _index(db: Session, document) -> None:
    """Lance l'indexation ; un échec laisse le document en statut 'failed'."""
    try:
        DocumentPipeline.process_document(db, document)
    except DocumentPipelineError:
        pass
    db.refresh(document)


def _get_or_404(db: Session, document_id: int):
    document = DocumentService.get_document_by_id(db, document_id)
    if document is None:
        raise SmartCampusException("Document introuvable.", status_code=404)
    return document


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    file: UploadFile = File(...),
    etablissement: str = Form(...),
    programme_id: int = Form(...),
    programme_pedagogique_id: int | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(catalogue_writer),
):
    file_path = None
    committed = False

    try:
        try:
            document_data = DocumentCreate(
                original_filename=file.filename or "",
                etablissement=etablissement,
                programme_id=programme_id,
                programme_pedagogique_id=programme_pedagogique_id,
            )
        except ValidationError as exc:
            message = "; ".join(
                str(error.get("msg", "")) for error in exc.errors()
            )
            raise SmartCampusException(
                f"Données invalides : {message}", status_code=400
            ) from exc

        file_path, file_size = _save_or_400(file)

        document = DocumentService.create_document(
            db,
            filename=Path(file_path).name,
            original_filename=document_data.original_filename,
            file_path=file_path,
            content_type=file.content_type or "application/octet-stream",
            file_size=file_size,
            etablissement=document_data.etablissement,
            programme_id=document_data.programme_id,
            programme_pedagogique_id=document_data.programme_pedagogique_id,
            uploaded_by=current_user.id,
        )

        # 1. Enregistrer le document dans PostgreSQL
        db.commit()
        committed = True
        db.refresh(document)

    except Exception:
        db.rollback()
        if not committed:
            _safe_delete_file(file_path)
        raise

    finally:
        file.file.close()

    # 2. Indexer (extraction, chunking, embeddings).
    # Le document reste enregistré même si l'indexation échoue.
    _index(db, document)
    return document


@router.post(
    "/{document_id}/versions",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_new_version(
    document_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(catalogue_writer),
):
    """
    Remplace le fichier d'un document existant par une nouvelle version.

    - ``current_version`` est incrémenté et le nouveau fichier est indexé ;
    - ``indexed_version`` ne bascule sur la nouvelle version qu'en cas de
      succès : si l'indexation échoue, la recherche continue d'utiliser
      l'ancienne version (contrat SA-47 / SA-51) ;
    - les chunks des versions précédentes sont conservés (historique).
    """
    document = _get_or_404(db, document_id)

    new_path = None
    committed = False

    try:
        if not file.filename:
            raise SmartCampusException(
                "Le nom du fichier est obligatoire.", status_code=400
            )

        new_path, file_size = _save_or_400(file)

        old_path = document.file_path

        document.filename = Path(new_path).name
        document.original_filename = file.filename[:255]
        document.file_path = new_path
        document.content_type = file.content_type or "application/octet-stream"
        document.file_size = file_size
        document.current_version = document.current_version + 1
        document.status = "uploaded"
        document.indexing_error = None
        document.uploaded_by = current_user.id

        db.commit()
        committed = True
        db.refresh(document)

    except Exception:
        db.rollback()
        if not committed:
            _safe_delete_file(new_path)
        raise

    finally:
        file.file.close()

    # L'ancien fichier n'est plus référencé : son contenu reste disponible
    # dans les chunks historiques.
    if old_path != new_path:
        _safe_delete_file(old_path)

    _index(db, document)
    return document


@router.post(
    "/{document_id}/reindex",
    response_model=DocumentResponse,
)
def reindex_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(catalogue_writer),
):
    """Relance l'indexation de la version courante (ex. après un échec)."""
    document = _get_or_404(db, document_id)
    _index(db, document)
    return document


@router.get(
    "/",
    response_model=list[DocumentResponse],
)
def list_documents(
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(catalogue_writer),
):
    if skip < 0 or limit < 1 or limit > 100:
        raise SmartCampusException(
            "Paramètres de pagination invalides.",
            status_code=400,
        )

    return DocumentService.list_documents(
        db,
        skip=skip,
        limit=limit,
    )


# Déclarée avant "/{document_id}" pour ne pas être lue comme un identifiant.
@router.get(
    "/indexation",
    response_model=IndexationSuivi,
)
def get_indexation_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(catalogue_writer),
):
    """Suivi des mises à jour de la base vectorielle (SA-94)."""
    return DocumentService.get_indexation_status(db)


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
)
def get_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(catalogue_writer),
):
    return _get_or_404(db, document_id)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(catalogue_writer),
):
    document = _get_or_404(db, document_id)
    file_path = document.file_path

    try:
        # Les chunks sont supprimés en cascade (ON DELETE CASCADE).
        DocumentService.delete_document(db, document)
        db.commit()
    except Exception:
        db.rollback()
        raise

    _safe_delete_file(file_path)
    return None

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy.orm import Session

from app.core.dependencies import catalogue_writer
from app.db.models import User
from app.db.session import get_db
from app.schemas.document import DocumentCreate, DocumentResponse
from app.services.document_service import DocumentService
from app.services.document_storage import (
        DocumentStorageError,
        save_document,
        delete_document,
)
from app.core.exceptions import SmartCampusException
from app.services.document_pipeline import DocumentPipeline, DocumentPipelineError

router = APIRouter(
    prefix="/api/documents",
    tags=["Documents"],
)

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
        document_data = DocumentCreate(
            original_filename=file.filename or "",
            etablissement=etablissement,
            programme_id=programme_id,
            programme_pedagogique_id=programme_pedagogique_id,
        )

        file_path, file_size = save_document(file)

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

        # 2. Lancer le pipeline d'indexation
        try:
            DocumentPipeline.process_document(db, document)

        except DocumentPipelineError:
            # Le document reste enregistré même si l'indexation échoue.
            db.refresh(document)
            return document

        # 3. Récupérer le statut final
        db.refresh(document)

        return document

    except Exception:
        db.rollback()

        if file_path and not committed:
            try:
                delete_document(file_path)
            except DocumentStorageError:
                pass

        raise

    finally:
        file.file.close()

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


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
)
def get_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(catalogue_writer),
):
    document = DocumentService.get_document_by_id(db, document_id)

    if document is None:
        raise SmartCampusException(
            "Document introuvable.",
            status_code=404,
        )

    return document


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(catalogue_writer),
):
    document = DocumentService.get_document_by_id(db, document_id)

    if document is None:
        raise SmartCampusException(
            "Document introuvable.",
            status_code=404,
        )

    file_path = document.file_path

    try:
        DocumentService.delete_document(db, document)
        db.commit()

    except Exception:
        db.rollback()
        raise

    try:
        delete_document(file_path)
    except DocumentStorageError:
        # Les métadonnées sont supprimées.
        # Le fichier restant devra être nettoyé séparément.
        pass

    return None


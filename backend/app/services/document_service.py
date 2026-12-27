
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import SmartCampusException
from app.db.models import Document, DocumentChunk
from app.services.formation_service import FormationService
from app.services.programme_pedagogique_service import (
    ProgrammePedagogiqueService,
)


class DocumentService:

    @staticmethod
    def create_document(
        db: Session,
        *,
        filename: str,
        original_filename: str,
        file_path: str,
        content_type: str,
        file_size: int,
        etablissement: str,
        programme_id: int,
        programme_pedagogique_id: int | None = None,
        uploaded_by: int | None = None,
    ) -> Document:

        # Vérifier l'existence de la formation
        formation = FormationService.get_formation_by_id(programme_id)

        if formation is None:
            raise SmartCampusException(
                message=f"Formation ID {programme_id} introuvable.",
                status_code=400,
            )

        # Vérifier la cohérence de l'établissement
        if formation["etablissement"].strip().upper() != etablissement.strip().upper():
            raise SmartCampusException(
                message="L'établissement ne correspond pas à la formation.",
                status_code=400,
            )

        # Vérifier le programme pédagogique
        if programme_pedagogique_id is not None:
            programme_pedagogique = (
                ProgrammePedagogiqueService.get_programme_pedagogique_by_id(
                    programme_pedagogique_id
                )
            )

            if programme_pedagogique is None:
                raise SmartCampusException(
                    message="Programme pédagogique introuvable.",
                    status_code=400,
                )

            if programme_pedagogique["programme_id"] != programme_id:
                raise SmartCampusException(
                    message="Le programme pédagogique ne correspond pas à la formation.",
                    status_code=400,
                )

        # Enregistrer les métadonnées
        document = Document(
            filename=filename,
            original_filename=original_filename,
            file_path=file_path,
            content_type=content_type,
            file_size=file_size,
            programme_id=programme_id,
            programme_pedagogique_id=programme_pedagogique_id,
            status="uploaded",
            uploaded_by=uploaded_by,
        )

        db.add(document)
        db.flush()

        return document

    @staticmethod
    def get_document_by_id(
        db: Session,
        document_id: int,
    ) -> Document | None:
        return db.get(Document, document_id)

    @staticmethod
    def list_documents(
        db: Session,
        *,
        skip: int = 0,
        limit: int = 20,
        uploaded_by: int | None = None,
    ) -> list[Document]:

        statement = select(Document)

        if uploaded_by is not None:
            statement = statement.where(
                Document.uploaded_by == uploaded_by
            )

        statement = (
            statement
            .order_by(Document.created_at.desc())
            .offset(skip)
            .limit(limit)
        )

        return list(db.scalars(statement).all())

    @staticmethod
    def delete_document(
        db: Session,
        document: Document,
    ) -> None:
        db.delete(document)
        db.flush()

    @staticmethod
    def get_indexation_status(db: Session) -> dict:
        """État de la base vectorielle, globalement et par document.

        Seuls les chunks de ``indexed_version`` sont comptés : ce sont ceux
        que la recherche utilise, les autres versions étant l'historique.
        """
        rows = db.execute(
            select(
                Document.id,
                Document.status,
                Document.current_version,
                Document.indexed_version,
                func.count(DocumentChunk.id).label("chunks"),
                func.max(DocumentChunk.created_at).label("indexed_at"),
            )
            .outerjoin(
                DocumentChunk,
                and_(
                    DocumentChunk.document_id == Document.id,
                    DocumentChunk.document_version == Document.indexed_version,
                ),
            )
            .group_by(
                Document.id,
                Document.status,
                Document.current_version,
                Document.indexed_version,
            )
            .order_by(Document.id)
        ).all()

        en_echec = sum(row.status == "failed" for row in rows)
        a_jour = sum(
            row.status == "indexed" and row.indexed_version == row.current_version
            for row in rows
        )

        return {
            "total_documents": len(rows),
            "a_jour": a_jour,
            "en_echec": en_echec,
            "en_attente": len(rows) - a_jour - en_echec,
            "chunks_actifs": sum(row.chunks for row in rows),
            "derniere_indexation": max(
                (row.indexed_at for row in rows if row.indexed_at), default=None
            ),
            "documents": [
                {
                    "document_id": row.id,
                    "chunks_actifs": row.chunks,
                    "derniere_indexation": row.indexed_at,
                }
                for row in rows
            ],
        }

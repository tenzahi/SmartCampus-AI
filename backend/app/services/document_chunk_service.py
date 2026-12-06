
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import DocumentChunk


class DocumentChunkService:

    @staticmethod
    def delete_document_chunks(
        db: Session,
        document_id: int,
        document_version: int,
    ) -> None:
        """Supprime les chunks d'une version précise du document."""

        statement = delete(DocumentChunk).where(
            DocumentChunk.document_id == document_id,
            DocumentChunk.document_version == document_version,
        )

        db.execute(statement)

    @staticmethod
    def create_chunks(
        db: Session,
        chunks: list[dict],
    ) -> list[DocumentChunk]:
        """Ajoute plusieurs chunks à la session."""

        document_chunks = [
            DocumentChunk(**chunk)
            for chunk in chunks
        ]

        db.add_all(document_chunks)
        db.flush()

        return document_chunks

    @staticmethod
    def get_document_chunks(
        db: Session,
        document_id: int,
        document_version: int,
    ) -> list[DocumentChunk]:
        """Récupère les chunks d'une version du document."""

        statement = (
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.document_version == document_version,
            )
            .order_by(DocumentChunk.chunk_index)
        )

        return list(db.scalars(statement).all())

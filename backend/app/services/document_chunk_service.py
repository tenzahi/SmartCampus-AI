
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
        statement = delete(DocumentChunk).where(
            DocumentChunk.document_id == document_id,
            DocumentChunk.document_version == document_version,
        )
        db.execute(statement)
        db.flush()

    @staticmethod
    def create_chunks(
        db: Session,
        chunks: list[dict],
    ) -> list[DocumentChunk]:
        if not chunks:
            return []

        records = [
            DocumentChunk(**chunk)
            for chunk in chunks
        ]

        db.add_all(records)
        db.flush()

        return records

    @staticmethod
    def get_document_chunks(
        db: Session,
        document_id: int,
        document_version: int,
    ) -> list[DocumentChunk]:
        statement = (
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.document_version == document_version,
            )
            .order_by(DocumentChunk.chunk_index)
        )

        return list(db.scalars(statement).all())

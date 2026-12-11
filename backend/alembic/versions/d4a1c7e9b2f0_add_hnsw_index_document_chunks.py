"""add HNSW index and unique constraint on document_chunks

Index de recherche vectorielle approchée (pgvector HNSW, distance cosinus)
utilisé par la recherche RAG (SA-51) : ORDER BY embedding <=> :query.

Revision ID: d4a1c7e9b2f0
Revises: 7adce52b9fe3
"""

from typing import Sequence, Union

from alembic import op


revision: str = "d4a1c7e9b2f0"
down_revision: Union[str, None] = "7adce52b9fe3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


INDEX_NAME = "ix_document_chunks_embedding_hnsw"
UNIQUE_NAME = "uq_document_chunk_version_index"


def upgrade() -> None:
    # Contrainte déclarée dans le modèle DocumentChunk mais absente de la
    # migration b5ab347c09ef : un chunk_index est unique par version.
    op.create_unique_constraint(
        UNIQUE_NAME,
        "document_chunks",
        ["document_id", "document_version", "chunk_index"],
    )

    op.execute(
        f"""
        CREATE INDEX IF NOT EXISTS {INDEX_NAME}
        ON document_chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
        """
    )


def downgrade() -> None:
    op.execute(f"DROP INDEX IF EXISTS {INDEX_NAME}")
    op.execute(
        f"ALTER TABLE document_chunks DROP CONSTRAINT IF EXISTS {UNIQUE_NAME}"
    )

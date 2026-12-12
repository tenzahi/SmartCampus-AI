"""create equivalence request tables

Revision ID: b7d0a6c4e219
Revises: c9e6f4a12d30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "b7d0a6c4e219"
down_revision: Union[str, Sequence[str], None] = "c9e6f4a12d30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "equivalence_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("origin_institution", sa.String(length=200), nullable=False),
        sa.Column("origin_country", sa.String(length=100), nullable=False),
        sa.Column("origin_degree", sa.String(length=200), nullable=False),
        sa.Column("origin_level", sa.String(length=100), nullable=False),
        sa.Column("graduation_year", sa.SmallInteger(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="draft",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'processing', 'review_required', "
            "'submitted', 'cancelled', 'completed')",
            name="ck_equivalence_requests_status",
        ),
        sa.CheckConstraint(
            "graduation_year IS NULL OR graduation_year >= 1900",
            name="ck_equivalence_requests_graduation_year",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_equivalence_requests_user_id",
        "equivalence_requests",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "equivalence_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("document_type", sa.String(length=32), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("mime_type", sa.String(length=127), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="uploaded",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "document_type IN ('transcript', 'course_description')",
            name="ck_equivalence_documents_document_type",
        ),
        sa.CheckConstraint(
            "status IN ('uploaded', 'processing', 'extracted', 'failed', "
            "'rejected')",
            name="ck_equivalence_documents_status",
        ),
        sa.CheckConstraint(
            "original_filename <> ''",
            name="ck_equivalence_documents_original_filename",
        ),
        sa.CheckConstraint(
            "storage_key <> ''",
            name="ck_equivalence_documents_storage_key",
        ),
        sa.CheckConstraint(
            "size_bytes > 0",
            name="ck_equivalence_documents_size_bytes",
        ),
        sa.CheckConstraint(
            "length(sha256) = 64",
            name="ck_equivalence_documents_sha256_length",
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["equivalence_requests.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "storage_key",
            name="uq_equivalence_documents_storage_key",
        ),
    )
    op.create_index(
        "ix_equivalence_documents_request_id",
        "equivalence_documents",
        ["request_id"],
        unique=False,
    )

    op.create_table(
        "extracted_courses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("course_name", sa.String(length=200), nullable=True),
        sa.Column("course_code", sa.String(length=50), nullable=True),
        sa.Column("credits", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("hours", sa.Numeric(precision=7, scale=2), nullable=True),
        sa.Column("grade", sa.Numeric(precision=7, scale=2), nullable=True),
        sa.Column(
            "extracted_data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "correction_status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "correction_status IN ('pending', 'corrected', 'confirmed')",
            name="ck_extracted_courses_correction_status",
        ),
        sa.CheckConstraint(
            "credits IS NULL OR credits >= 0",
            name="ck_extracted_courses_credits",
        ),
        sa.CheckConstraint(
            "hours IS NULL OR hours >= 0",
            name="ck_extracted_courses_hours",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["equivalence_documents.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_extracted_courses_document_id",
        "extracted_courses",
        ["document_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_extracted_courses_document_id",
        table_name="extracted_courses",
    )
    op.drop_index(
        "ix_equivalence_documents_request_id",
        table_name="equivalence_documents",
    )
    op.drop_index(
        "ix_equivalence_requests_user_id",
        table_name="equivalence_requests",
    )
    op.drop_table("extracted_courses")
    op.drop_table("equivalence_documents")
    op.drop_table("equivalence_requests")

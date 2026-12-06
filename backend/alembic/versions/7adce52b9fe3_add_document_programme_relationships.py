
"""add document programme relationships

Revision ID: 7adce52b9fe3
Revises: b5ab347c09ef
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7adce52b9fe3"
down_revision: Union[str, None] = "b5ab347c09ef"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("programme_id", sa.Integer(), nullable=False),
    )

    op.add_column(
        "documents",
        sa.Column("programme_pedagogique_id", sa.Integer(), nullable=True),
    )

    op.create_foreign_key(
        "fk_documents_programme_id",
        "documents",
        "programmes",
        ["programme_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_foreign_key(
        "fk_documents_programme_pedagogique_id",
        "documents",
        "programmes_pedagogiques",
        ["programme_pedagogique_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_index(
        "ix_documents_programme_id",
        "documents",
        ["programme_id"],
    )

    op.create_index(
        "ix_documents_programme_pedagogique_id",
        "documents",
        ["programme_pedagogique_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_documents_programme_pedagogique_id",
        table_name="documents",
    )

    op.drop_index(
        "ix_documents_programme_id",
        table_name="documents",
    )

    op.drop_constraint(
        "fk_documents_programme_pedagogique_id",
        "documents",
        type_="foreignkey",
    )

    op.drop_constraint(
        "fk_documents_programme_id",
        "documents",
        type_="foreignkey",
    )

    op.drop_column("documents", "programme_pedagogique_id")
    op.drop_column("documents", "programme_id")

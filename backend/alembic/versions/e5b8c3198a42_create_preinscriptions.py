"""Create preinscriptions table.

Revision ID: e5b8c3198a42
Revises: d4a9f2087c31
Create Date: 2026-12-01 23:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e5b8c3198a42"
down_revision: Union[str, Sequence[str], None] = "d4a9f2087c31"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "preinscriptions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("programme_id", sa.Integer(), nullable=False),
        sa.Column("specialite_id", sa.Integer(), nullable=True),
        sa.Column("academic_year", sa.String(length=20), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=True),
        sa.Column("last_name", sa.String(length=100), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=40), nullable=True),
        sa.Column("nationality", sa.String(length=100), nullable=True),
        sa.Column("education_level", sa.String(length=100), nullable=True),
        sa.Column("origin_institution", sa.String(length=200), nullable=True),
        sa.Column("motivation", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="draft",
            nullable=False,
        ),
        sa.Column("decision_comment", sa.Text(), nullable=True),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'under_review', 'accepted', 'rejected')",
            name="ck_preinscriptions_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_preinscriptions_user_id", "preinscriptions", ["user_id"])
    op.create_index(
        "ix_preinscriptions_programme_id", "preinscriptions", ["programme_id"]
    )
    op.create_index("ix_preinscriptions_status", "preinscriptions", ["status"])


def downgrade() -> None:
    op.drop_index("ix_preinscriptions_status", table_name="preinscriptions")
    op.drop_index("ix_preinscriptions_programme_id", table_name="preinscriptions")
    op.drop_index("ix_preinscriptions_user_id", table_name="preinscriptions")
    op.drop_table("preinscriptions")

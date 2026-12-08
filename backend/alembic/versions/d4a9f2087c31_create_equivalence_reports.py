"""Create versioned equivalence reports and decision history.

Revision ID: d4a9f2087c31
Revises: b7d0a6c4e219
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d4a9f2087c31"
down_revision: Union[str, Sequence[str], None] = "b7d0a6c4e219"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "equivalence_reports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("programme_pedagogique_id", sa.Integer(), nullable=False),
        sa.Column("programme_name", sa.String(length=255), nullable=False),
        sa.Column("academic_year", sa.String(length=32), nullable=True),
        sa.Column("comparison_status", sa.String(length=40), nullable=False),
        sa.Column("overall_score", sa.Numeric(precision=5, scale=2)),
        sa.Column(
            "comparison_data",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="à examiner",
            nullable=False,
        ),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("decision_by_user_id", sa.Integer(), nullable=True),
        sa.Column("decision_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_comment", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('à examiner', 'validé', 'refusé')",
            name="ck_equivalence_reports_status",
        ),
        sa.CheckConstraint(
            "comparison_status IN ('compared', 'no_candidate_courses', "
            "'insufficient_candidate_data', 'insufficient_catalogue')",
            name="ck_equivalence_reports_comparison_status",
        ),
        sa.CheckConstraint(
            "overall_score IS NULL OR "
            "(overall_score >= 0 AND overall_score <= 100)",
            name="ck_equivalence_reports_overall_score",
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["equivalence_requests.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["decision_by_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_equivalence_reports_request_id",
        "equivalence_reports",
        ["request_id"],
        unique=False,
    )
    op.create_index(
        "ix_equivalence_reports_status_generated_at",
        "equivalence_reports",
        ["status", "generated_at"],
        unique=False,
    )

    op.create_table(
        "equivalence_decisions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("report_id", sa.Integer(), nullable=False),
        sa.Column("reviewer_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewer_name", sa.String(length=200), nullable=False),
        sa.Column("reviewer_email", sa.String(length=255), nullable=False),
        sa.Column("previous_status", sa.String(length=20), nullable=False),
        sa.Column("decision", sa.String(length=20), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "previous_status IN ('à examiner', 'validé', 'refusé')",
            name="ck_equivalence_decisions_previous_status",
        ),
        sa.CheckConstraint(
            "decision IN ('validé', 'refusé')",
            name="ck_equivalence_decisions_decision",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["equivalence_reports.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_equivalence_decisions_report_id",
        "equivalence_decisions",
        ["report_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_equivalence_decisions_report_id",
        table_name="equivalence_decisions",
    )
    op.drop_table("equivalence_decisions")
    op.drop_index(
        "ix_equivalence_reports_status_generated_at",
        table_name="equivalence_reports",
    )
    op.drop_index(
        "ix_equivalence_reports_request_id",
        table_name="equivalence_reports",
    )
    op.drop_table("equivalence_reports")

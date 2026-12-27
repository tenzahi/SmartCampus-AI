"""Create feedback analysis tables for FB-02.

Revision ID: c9d8e7f6a5b4
Revises: b8e1c2d3f4a5
Create Date: 2026-03-13 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "c9d8e7f6a5b4"
down_revision: Union[str, Sequence[str], None] = "b8e1c2d3f4a5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "feedback_analysis_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("triggered_by_user_id", sa.Integer(), nullable=True),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("prompt_version", sa.String(length=50), nullable=False),
        sa.Column("input_feedback_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("analyzed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("global_summary", sa.Text(), nullable=True),
        sa.Column("global_recommendations_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("recurring_problems_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending','running','completed','completed_with_errors','failed')",
            name="ck_feedback_analysis_runs_status",
        ),
        sa.ForeignKeyConstraint(["triggered_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_feedback_analysis_runs_created_at", "feedback_analysis_runs", ["created_at"])
    op.create_index("ix_feedback_analysis_runs_status", "feedback_analysis_runs", ["status"])
    op.create_index("ix_feedback_analysis_runs_triggered_by_user_id", "feedback_analysis_runs", ["triggered_by_user_id"])

    op.create_table(
        "feedback_analysis_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("feedback_id", sa.Integer(), nullable=True),
        sa.Column("message_id", sa.Integer(), nullable=True),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_feedback_id", sa.Integer(), nullable=False),
        sa.Column("source_message_id", sa.Integer(), nullable=False),
        sa.Column("source_conversation_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("reason_code", sa.String(length=30), nullable=True),
        sa.Column("candidate_comment", sa.Text(), nullable=True),
        sa.Column("assistant_message_content", sa.Text(), nullable=True),
        sa.Column("context_messages_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("source_feedback_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_content_hash", sa.String(length=64), nullable=False),
        sa.Column("ai_category", sa.String(length=50), nullable=True),
        sa.Column("problem_summary", sa.Text(), nullable=True),
        sa.Column("improvement_suggestion", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Numeric(4, 3), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending','analyzed','failed','skipped')",
            name="ck_feedback_analysis_items_status",
        ),
        sa.CheckConstraint(
            "ai_category IS NULL OR ai_category IN ('incorrect_information','incomplete_answer','irrelevant_answer','unclear_or_unhelpful_tone','missing_official_source','other')",
            name="ck_feedback_analysis_items_category",
        ),
        sa.ForeignKeyConstraint(["run_id"], ["feedback_analysis_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["feedback_id"], ["message_feedbacks.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "source_feedback_id", name="uq_feedback_analysis_items_run_feedback"),
    )
    op.create_index("ix_feedback_analysis_items_run_id", "feedback_analysis_items", ["run_id"])
    op.create_index("ix_feedback_analysis_items_feedback_id", "feedback_analysis_items", ["source_feedback_id"])
    op.create_index("ix_feedback_analysis_items_status", "feedback_analysis_items", ["status"])
    op.create_index(
        "ix_feedback_analysis_items_feedback_hash",
        "feedback_analysis_items",
        ["source_feedback_id", "source_content_hash"],
    )


def downgrade() -> None:
    op.drop_index("ix_feedback_analysis_items_feedback_hash", table_name="feedback_analysis_items")
    op.drop_index("ix_feedback_analysis_items_status", table_name="feedback_analysis_items")
    op.drop_index("ix_feedback_analysis_items_feedback_id", table_name="feedback_analysis_items")
    op.drop_index("ix_feedback_analysis_items_run_id", table_name="feedback_analysis_items")
    op.drop_table("feedback_analysis_items")

    op.drop_index("ix_feedback_analysis_runs_triggered_by_user_id", table_name="feedback_analysis_runs")
    op.drop_index("ix_feedback_analysis_runs_status", table_name="feedback_analysis_runs")
    op.drop_index("ix_feedback_analysis_runs_created_at", table_name="feedback_analysis_runs")
    op.drop_table("feedback_analysis_runs")

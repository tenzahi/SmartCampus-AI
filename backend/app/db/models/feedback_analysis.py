from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

RUN_STATUSES = (
    "pending",
    "running",
    "completed",
    "completed_with_errors",
    "failed",
)
ITEM_STATUSES = ("pending", "analyzed", "failed", "skipped")
AI_CATEGORIES = (
    "incorrect_information",
    "incomplete_answer",
    "irrelevant_answer",
    "unclear_or_unhelpful_tone",
    "missing_official_source",
    "other",
)


class FeedbackAnalysisRun(Base):
    __tablename__ = "feedback_analysis_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','running','completed','completed_with_errors','failed')",
            name="ck_feedback_analysis_runs_status",
        ),
        Index("ix_feedback_analysis_runs_created_at", "created_at"),
        Index("ix_feedback_analysis_runs_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    triggered_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(50), nullable=False)
    input_feedback_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    analyzed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    global_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    global_recommendations_json: Mapped[list | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    recurring_problems_json: Mapped[list | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FeedbackAnalysisItem(Base):
    __tablename__ = "feedback_analysis_items"
    __table_args__ = (
        UniqueConstraint("run_id", "source_feedback_id", name="uq_feedback_analysis_items_run_feedback"),
        CheckConstraint(
            "status IN ('pending','analyzed','failed','skipped')",
            name="ck_feedback_analysis_items_status",
        ),
        CheckConstraint(
            "ai_category IS NULL OR ai_category IN ("
            "'incorrect_information','incomplete_answer','irrelevant_answer',"
            "'unclear_or_unhelpful_tone','missing_official_source','other')",
            name="ck_feedback_analysis_items_category",
        ),
        Index("ix_feedback_analysis_items_run_id", "run_id"),
        Index("ix_feedback_analysis_items_feedback_id", "source_feedback_id"),
        Index("ix_feedback_analysis_items_status", "status"),
        Index("ix_feedback_analysis_items_feedback_hash", "source_feedback_id", "source_content_hash"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("feedback_analysis_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    feedback_id: Mapped[int | None] = mapped_column(
        ForeignKey("message_feedbacks.id", ondelete="SET NULL"),
        nullable=True,
    )
    message_id: Mapped[int | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    # Snapshots for traceability/history even if source rows are deleted.
    source_feedback_id: Mapped[int] = mapped_column(Integer, nullable=False)
    source_message_id: Mapped[int] = mapped_column(Integer, nullable=False)
    source_conversation_id: Mapped[str] = mapped_column(String(36), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    reason_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    candidate_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    assistant_message_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    context_messages_json: Mapped[list | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    source_feedback_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ai_category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    problem_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    improvement_suggestion: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

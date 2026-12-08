from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.equivalence_request import EquivalenceRequest
    from app.db.models.user import User


class EquivalenceReport(Base):
    __tablename__ = "equivalence_reports"
    __table_args__ = (
        CheckConstraint(
            "status IN ('à examiner', 'validé', 'refusé')",
            name="ck_equivalence_reports_status",
        ),
        CheckConstraint(
            "comparison_status IN ('compared', 'no_candidate_courses', "
            "'insufficient_candidate_data', 'insufficient_catalogue')",
            name="ck_equivalence_reports_comparison_status",
        ),
        CheckConstraint(
            "overall_score IS NULL OR "
            "(overall_score >= 0 AND overall_score <= 100)",
            name="ck_equivalence_reports_overall_score",
        ),
        Index("ix_equivalence_reports_request_id", "request_id"),
        Index(
            "ix_equivalence_reports_status_generated_at",
            "status",
            "generated_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("equivalence_requests.id", ondelete="RESTRICT"),
        nullable=False,
    )
    programme_pedagogique_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    programme_name: Mapped[str] = mapped_column(String(255), nullable=False)
    academic_year: Mapped[str | None] = mapped_column(String(32))
    comparison_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )
    overall_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    comparison_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="à examiner",
        server_default="à examiner",
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    decision_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    decision_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )
    decision_comment: Mapped[str | None] = mapped_column(Text)

    request: Mapped[EquivalenceRequest] = relationship(
        back_populates="reports"
    )
    decision_by_user: Mapped[User | None] = relationship(
        foreign_keys=[decision_by_user_id]
    )
    decisions: Mapped[list[EquivalenceDecision]] = relationship(
        back_populates="report",
        order_by="EquivalenceDecision.created_at, EquivalenceDecision.id",
    )


class EquivalenceDecision(Base):
    __tablename__ = "equivalence_decisions"
    __table_args__ = (
        CheckConstraint(
            "previous_status IN ('à examiner', 'validé', 'refusé')",
            name="ck_equivalence_decisions_previous_status",
        ),
        CheckConstraint(
            "decision IN ('validé', 'refusé')",
            name="ck_equivalence_decisions_decision",
        ),
        Index("ix_equivalence_decisions_report_id", "report_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("equivalence_reports.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    reviewer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    reviewer_email: Mapped[str] = mapped_column(String(255), nullable=False)
    previous_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    report: Mapped[EquivalenceReport] = relationship(
        back_populates="decisions"
    )
    reviewer: Mapped[User | None] = relationship(
        foreign_keys=[reviewer_user_id]
    )

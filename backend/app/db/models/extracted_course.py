from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.equivalence_document import EquivalenceDocument


class ExtractedCourse(Base):
    __tablename__ = "extracted_courses"
    __table_args__ = (
        CheckConstraint(
            "correction_status IN ('pending', 'corrected', 'confirmed')",
            name="ck_extracted_courses_correction_status",
        ),
        CheckConstraint(
            "credits IS NULL OR credits >= 0",
            name="ck_extracted_courses_credits",
        ),
        CheckConstraint(
            "hours IS NULL OR hours >= 0",
            name="ck_extracted_courses_hours",
        ),
        Index("ix_extracted_courses_document_id", "document_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("equivalence_documents.id", ondelete="RESTRICT"),
        nullable=False,
    )
    course_name: Mapped[str | None] = mapped_column(String(200))
    course_code: Mapped[str | None] = mapped_column(String(50))
    credits: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    hours: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    grade: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    extracted_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    correction_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    document: Mapped[EquivalenceDocument] = relationship(
        back_populates="extracted_courses"
    )

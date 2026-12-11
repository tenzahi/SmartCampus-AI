from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.equivalence_document import EquivalenceDocument
    from app.db.models.equivalence_report import EquivalenceReport
    from app.db.models.user import User


class EquivalenceRequest(Base):
    __tablename__ = "equivalence_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'processing', 'review_required', "
            "'submitted', 'cancelled', 'completed')",
            name="ck_equivalence_requests_status",
        ),
        CheckConstraint(
            "graduation_year IS NULL OR graduation_year >= 1900",
            name="ck_equivalence_requests_graduation_year",
        ),
        Index("ix_equivalence_requests_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    origin_institution: Mapped[str] = mapped_column(
        String(200), nullable=False
    )
    origin_country: Mapped[str] = mapped_column(String(100), nullable=False)
    origin_degree: Mapped[str] = mapped_column(String(200), nullable=False)
    origin_level: Mapped[str] = mapped_column(String(100), nullable=False)
    graduation_year: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="draft",
        server_default="draft",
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

    user: Mapped[User] = relationship()
    documents: Mapped[list[EquivalenceDocument]] = relationship(
        back_populates="request"
    )
    reports: Mapped[list[EquivalenceReport]] = relationship(
        back_populates="request"
    )

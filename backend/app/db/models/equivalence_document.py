from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.equivalence_request import EquivalenceRequest
    from app.db.models.extracted_course import ExtractedCourse


class EquivalenceDocument(Base):
    __tablename__ = "equivalence_documents"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('transcript', 'course_description')",
            name="ck_equivalence_documents_document_type",
        ),
        CheckConstraint(
            "status IN ('uploaded', 'processing', 'extracted', 'failed', "
            "'rejected')",
            name="ck_equivalence_documents_status",
        ),
        CheckConstraint(
            "original_filename <> ''",
            name="ck_equivalence_documents_original_filename",
        ),
        CheckConstraint(
            "storage_key <> ''",
            name="ck_equivalence_documents_storage_key",
        ),
        CheckConstraint(
            "size_bytes > 0",
            name="ck_equivalence_documents_size_bytes",
        ),
        CheckConstraint(
            "length(sha256) = 64",
            name="ck_equivalence_documents_sha256_length",
        ),
        Index("ix_equivalence_documents_request_id", "request_id"),
        UniqueConstraint("storage_key", name="uq_equivalence_documents_storage_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("equivalence_requests.id", ondelete="RESTRICT"),
        nullable=False,
    )
    document_type: Mapped[str] = mapped_column(String(32), nullable=False)
    original_filename: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(127), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="uploaded",
        server_default="uploaded",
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

    request: Mapped[EquivalenceRequest] = relationship(
        back_populates="documents"
    )
    extracted_courses: Mapped[list[ExtractedCourse]] = relationship(
        back_populates="document"
    )

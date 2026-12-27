from datetime import datetime
from typing import Literal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

FeedbackRating = Literal["useful", "not_useful"]
FeedbackReasonCode = Literal["incorrect", "incomplete", "irrelevant"]


class MessageFeedback(Base):
    __tablename__ = "message_feedbacks"
    __table_args__ = (
        UniqueConstraint("message_id", "user_id", name="uq_message_feedbacks_message_user"),
        CheckConstraint(
            "rating IN ('useful', 'not_useful')",
            name="ck_message_feedbacks_rating",
        ),
        CheckConstraint(
            "reason_code IS NULL OR reason_code IN ('incorrect', 'incomplete', 'irrelevant')",
            name="ck_message_feedbacks_reason_code",
        ),
        CheckConstraint(
            "(rating = 'useful' AND reason_code IS NULL AND comment IS NULL) OR "
            "(rating = 'not_useful' AND reason_code IS NOT NULL)",
            name="ck_message_feedbacks_rating_fields",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[int] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rating: Mapped[str] = mapped_column(String(20), nullable=False)
    reason_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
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

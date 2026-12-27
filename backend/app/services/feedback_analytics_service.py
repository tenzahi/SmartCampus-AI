from __future__ import annotations

from datetime import date

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db.models import MessageFeedback
from app.schemas.feedback_analytics import (
    FeedbackAnalyticsReasonsResponse,
    FeedbackAnalyticsSummary,
    FeedbackAnalyticsTrendPoint,
    FeedbackAnalyticsTrendResponse,
)


def get_feedback_analytics_summary(db: Session) -> FeedbackAnalyticsSummary:
    """Return aggregated feedback statistics."""
    # Single query for all aggregates
    stmt = (
        select(
            func.count(MessageFeedback.id).label("total"),
            func.sum(
                case((MessageFeedback.rating == "useful", 1), else_=0)
            ).label("useful"),
            func.sum(
                case((MessageFeedback.rating == "not_useful", 1), else_=0)
            ).label("not_useful"),
            func.count(MessageFeedback.id).filter(
                (MessageFeedback.rating == "not_useful")
                & (MessageFeedback.reason_code == "incorrect")
            ).label("incorrect"),
            func.count(MessageFeedback.id).filter(
                (MessageFeedback.rating == "not_useful")
                & (MessageFeedback.reason_code == "incomplete")
            ).label("incomplete"),
            func.count(MessageFeedback.id).filter(
                (MessageFeedback.rating == "not_useful")
                & (MessageFeedback.reason_code == "irrelevant")
            ).label("irrelevant"),
        )
    )

    row = db.execute(stmt).one()
    total = row.total or 0
    useful = row.useful or 0
    not_useful = row.not_useful or 0

    return FeedbackAnalyticsSummary(
        total=total,
        useful=useful,
        not_useful=not_useful,
        reasons={
            "incorrect": row.incorrect or 0,
            "incomplete": row.incomplete or 0,
            "irrelevant": row.irrelevant or 0,
        },
    )


def get_feedback_analytics_trend(db: Session) -> FeedbackAnalyticsTrendResponse:
    """Return daily feedback trend (last 30 days)."""
    # Group by date (truncate to day)
    stmt = (
        select(
            func.date(MessageFeedback.created_at).label("date"),
            func.count(MessageFeedback.id).label("total"),
            func.sum(
                case((MessageFeedback.rating == "useful", 1), else_=0)
            ).label("useful"),
            func.sum(
                case((MessageFeedback.rating == "not_useful", 1), else_=0)
            ).label("not_useful"),
        )
        .group_by(func.date(MessageFeedback.created_at))
        .order_by(func.date(MessageFeedback.created_at).desc())
        .limit(30)
    )

    rows = db.execute(stmt).all()

    trend = [
        FeedbackAnalyticsTrendPoint(
            date=row.date, total=row.total, useful=row.useful, not_useful=row.not_useful
        )
        for row in rows
    ]

    return FeedbackAnalyticsTrendResponse(trend=trend)


def get_feedback_analytics_reasons(db: Session) -> FeedbackAnalyticsReasonsResponse:
    """Return feedback counts by reason code (negative feedback only)."""
    stmt = (
        select(
            MessageFeedback.reason_code,
            func.count(MessageFeedback.id).label("count"),
        )
        .where(MessageFeedback.rating == "not_useful")
        .where(MessageFeedback.reason_code.is_not(None))
        .group_by(MessageFeedback.reason_code)
    )

    rows = db.execute(stmt).all()

    reasons: dict[str, int] = {
        "incorrect": 0,
        "incomplete": 0,
        "irrelevant": 0,
    }

    for row in rows:
        if row.reason_code in reasons:
            reasons[row.reason_code] = row.count

    return FeedbackAnalyticsReasonsResponse(reasons=reasons)
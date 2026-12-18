from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_role
from app.db.models import User
from app.db.session import get_db
from app.schemas.feedback_analytics import (
    FeedbackAnalyticsReasonsResponse,
    FeedbackAnalyticsSummary,
    FeedbackAnalyticsTrendResponse,
)
from app.services.feedback_analytics_service import (
    get_feedback_analytics_reasons,
    get_feedback_analytics_summary,
    get_feedback_analytics_trend,
)

router = APIRouter(prefix="/api/admin/feedback-analytics", tags=["feedback-analytics"])

require_feedback_analytics_manager = require_role(["admin", "responsable_nau"])


@router.get(
    "/summary",
    response_model=FeedbackAnalyticsSummary,
    status_code=status.HTTP_200_OK,
    summary="Statistiques globales des feedbacks",
)
def get_feedback_analytics_summary_endpoint(
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_feedback_analytics_manager),
) -> FeedbackAnalyticsSummary:
    return get_feedback_analytics_summary(db)


@router.get(
    "/trend",
    response_model=FeedbackAnalyticsTrendResponse,
    status_code=status.HTTP_200_OK,
    summary="Évolution journalière des feedbacks (30 derniers jours)",
)
def get_feedback_analytics_trend_endpoint(
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_feedback_analytics_manager),
) -> FeedbackAnalyticsTrendResponse:
    return get_feedback_analytics_trend(db)


@router.get(
    "/reasons",
    response_model=FeedbackAnalyticsReasonsResponse,
    status_code=status.HTTP_200_OK,
    summary="Répartition des motifs de feedback négatif",
)
def get_feedback_analytics_reasons_endpoint(
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_feedback_analytics_manager),
) -> FeedbackAnalyticsReasonsResponse:
    return get_feedback_analytics_reasons(db)
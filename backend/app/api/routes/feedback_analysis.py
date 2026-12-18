from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_role
from app.db.models import User
from app.db.session import get_db
from app.schemas.feedback_analysis import (
    FeedbackAnalysisRunCreate,
    FeedbackAnalysisRunDetail,
    FeedbackAnalysisRunListResponse,
    FeedbackAnalysisRunRead,
)
from app.services.feedback_analysis_service import (
    FeedbackAnalysisConflictError,
    create_analysis_run,
    execute_analysis_run,
    get_run,
    list_run_items,
    list_runs,
)

router = APIRouter(prefix="/api/admin/feedback-analyses", tags=["feedback-analysis"])

require_feedback_analysis_manager = require_role(["admin", "responsable_nau"])


@router.post(
    "/runs",
    response_model=FeedbackAnalysisRunRead,
    status_code=status.HTTP_200_OK,
    summary="D?clencher manuellement une analyse des feedbacks n?gatifs",
)
def start_feedback_analysis_run(
    payload: FeedbackAnalysisRunCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_feedback_analysis_manager),
):
    try:
        run = create_analysis_run(db, triggered_by_user_id=current_user.id, payload=payload)
    except FeedbackAnalysisConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    # Ex?cution en arri?re-plan (FastAPI BackgroundTasks) : la t?che ouvre sa propre session DB.
    background_tasks.add_task(execute_analysis_run, run.id, max_feedbacks=payload.max_feedbacks, force=payload.force)
    return run


@router.get(
    "/runs",
    response_model=FeedbackAnalysisRunListResponse,
    summary="Lister les ex?cutions d'analyse des feedbacks",
)
def get_feedback_analysis_runs(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_feedback_analysis_manager),
):
    items, total = list_runs(db, skip=skip, limit=limit)
    return {"items": items, "total": total}


@router.get(
    "/runs/{run_id}",
    response_model=FeedbackAnalysisRunDetail,
    summary="Consulter le d?tail d'une ex?cution d'analyse",
)
def get_feedback_analysis_run_detail(
    run_id: int,
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_feedback_analysis_manager),
):
    run = get_run(db, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Analyse introuvable.")
    items = list_run_items(db, run_id)
    return {
        "id": run.id,
        "status": run.status,
        "triggered_by_user_id": run.triggered_by_user_id,
        "model_name": run.model_name,
        "prompt_version": run.prompt_version,
        "input_feedback_count": run.input_feedback_count,
        "analyzed_count": run.analyzed_count,
        "failed_count": run.failed_count,
        "skipped_count": run.skipped_count,
        "global_summary": run.global_summary,
        "global_recommendations_json": run.global_recommendations_json,
        "recurring_problems_json": run.recurring_problems_json,
        "error_message": run.error_message,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
        "created_at": run.created_at,
        "updated_at": run.updated_at,
        "items": items,
    }

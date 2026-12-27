from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_candidate
from app.db.models import User
from app.db.session import get_db
from app.schemas.feedback import MessageFeedbackRead, MessageFeedbackUpsert
from app.services.feedback_service import (
    FeedbackForbiddenError,
    FeedbackNotFoundError,
    upsert_message_feedback,
)

router = APIRouter(prefix="/api/messages", tags=["feedbacks"])


@router.post(
    "/{message_id}/feedback",
    response_model=MessageFeedbackRead,
    status_code=status.HTTP_200_OK,
    summary="Creer ou modifier le feedback d'une reponse assistant",
)
def upsert_feedback(
    message_id: int,
    payload: MessageFeedbackUpsert,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    try:
        return upsert_message_feedback(
            db,
            message_id=message_id,
            user=current_user,
            payload=payload,
        )
    except FeedbackNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FeedbackForbiddenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

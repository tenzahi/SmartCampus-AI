from fastapi import APIRouter, Depends
from redis import Redis
from sqlalchemy.orm import Session

from app.api.routes._service_call import call_service
from app.core.dependencies import require_candidate
from app.db.models import User
from app.db.redis_client import get_redis
from app.db.session import get_db
from app.schemas.companion_agent import (
    CompanionChatRequest,
    CompanionChatResponse,
    CompanionResumeResponse,
)
from app.services.companion_agent_service import CompanionAgentService


router = APIRouter(prefix="/api/companion", tags=["companion"])


@router.get(
    "/conversations/latest",
    response_model=CompanionResumeResponse | None,
    summary="Reprendre la dernière préinscription assistée",
)
def get_latest_companion_conversation(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: CompanionAgentService.get_latest_resume(db, current_user),
        "Erreur inattendue lors de la reprise de la préinscription.",
    )


@router.post(
    "/chat",
    response_model=CompanionChatResponse,
    summary="Échanger avec l'agent accompagnateur de préinscription",
)
def companion_chat(
    payload: CompanionChatRequest,
    db: Session = Depends(get_db),
    redis: Redis = Depends(get_redis),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: CompanionAgentService.handle_turn(
            db,
            redis,
            current_user,
            payload,
        ),
        "Erreur inattendue lors du traitement par l'agent accompagnateur.",
    )

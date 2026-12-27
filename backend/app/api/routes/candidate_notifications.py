"""Route des notifications intelligentes du candidat."""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.core.dependencies import require_candidate
from app.db.models import User
from app.db.redis_client import get_redis
from app.db.session import get_db
from app.services import candidate_notifications as service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/candidate", tags=["candidate-notifications"])


class ActionRecommandee(BaseModel):
    libelle: str
    lien: str


class NotificationOut(BaseModel):
    id: str
    type: Literal["dossier_incomplet", "document_manquant", "rappel", "decision", "information"]
    priorite: Literal["haute", "moyenne", "basse"]
    titre: str
    message: str
    action: ActionRecommandee | None = None


class ConseilOut(BaseModel):
    message: str
    source: Literal["ia", "regles"]


class CompteurOut(BaseModel):
    haute: int
    moyenne: int
    basse: int
    total: int


class NotificationsOut(BaseModel):
    notifications: list[NotificationOut]
    compteur: CompteurOut
    conseil: ConseilOut


@router.get("/notifications", response_model=NotificationsOut)
def mes_notifications(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    redis: Redis = Depends(get_redis),
    current_user: User = Depends(require_candidate),
):
    notifications = service.analyser_dossier(db, current_user)
    try:
        conseil, messages_llm = service.conseil(redis, current_user, notifications)
    except RedisError as erreur:
        logger.warning("Redis indisponible pour le conseil (%s)", erreur)
        conseil = {"message": service.conseil_par_regles(notifications), "source": "regles"}
        messages_llm = None
    if messages_llm is not None:
        # Le modèle travaille après la réponse : la page ne l'attend jamais.
        cle = service.cle_conseil(current_user, service.signature(current_user, notifications))
        background_tasks.add_task(service.generer_conseil_ia, redis, cle, messages_llm)
    return {
        "notifications": [n.en_dict() for n in notifications],
        "compteur": service.compter(notifications),
        "conseil": conseil,
    }

"""SA-67 : l'administration règle les outils de l'agent et consulte leur journal.

- GET  /api/admin/agent-tools                : la liste des outils et leurs réglages
- PUT  /api/admin/agent-tools/{nom}          : activer / désactiver, rôles, limite d'appels
- GET  /api/admin/agent-tools/journal        : les dernières demandes d'outils de l'agent

Réservé à l'administrateur et au Responsable NAU (SA-61 : « le responsable configure les outils »).
Chaque modification est aussi ajoutée au journal d'audit de l'administration.
"""
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import app.agent  # noqa: F401  (enregistre les outils dans le registre)
from app.agent.config import (
    LIMITE_APPELS_MAX,
    LIMITE_APPELS_MIN,
    ROLES_DU_CHAT,
    OutilConfig,
    depuis_la_base,
)
from app.agent.registry import REGISTRY
from app.core.dependencies import require_role
from app.db.models import AgentToolCall, AgentToolConfig, User
from app.db.session import get_db
from app.services.audit_service import record_admin_audit_event

router = APIRouter(prefix="/api/admin/agent-tools", tags=["agent"])

gestion_agent = require_role(["admin", "responsable_nau"])

JOURNAL_LIMITE_DEFAUT = 50
JOURNAL_LIMITE_MAX = 200


class OutilAgent(BaseModel):
    name: str
    description: str
    mutates: bool
    enabled: bool
    roles: list[str]
    max_calls_per_hour: int
    customized: bool
    updated_at: datetime | None = None
    updated_by_email: str | None = None


class OutilAgentReglage(BaseModel):
    enabled: bool
    roles: list[Literal["visiteur", "candidate"]] = Field(max_length=len(ROLES_DU_CHAT))
    max_calls_per_hour: int = Field(ge=LIMITE_APPELS_MIN, le=LIMITE_APPELS_MAX)


class AppelOutil(BaseModel):
    id: int
    created_at: datetime
    tool_name: str
    role: str
    decision: str
    duration_ms: int
    conversation_id: str | None = None
    arguments: dict[str, Any] | None = None


class JournalOutils(BaseModel):
    items: list[AppelOutil]
    decisions: dict[str, int]


def _outil(nom: str, ligne: AgentToolConfig | None) -> OutilAgent:
    spec = REGISTRY[nom]
    reglage = depuis_la_base(ligne) if ligne is not None else OutilConfig(roles=tuple(spec.roles))
    return OutilAgent(
        name=nom,
        description=spec.description,
        mutates=spec.mutates,
        enabled=reglage.actif,
        roles=list(reglage.roles),
        max_calls_per_hour=reglage.max_appels_par_heure,
        customized=ligne is not None,
        updated_at=ligne.updated_at if ligne is not None else None,
        updated_by_email=ligne.updated_by_email if ligne is not None else None,
    )


@router.get("", response_model=list[OutilAgent], summary="Lister les outils de l'agent")
def lister_outils(
    db: Session = Depends(get_db),
    _user: User = Depends(gestion_agent),
):
    lignes = {ligne.tool_name: ligne for ligne in db.scalars(select(AgentToolConfig))}
    return [_outil(nom, lignes.get(nom)) for nom in sorted(REGISTRY)]


@router.get("/journal", response_model=JournalOutils, summary="Dernières demandes d'outils")
def journal_outils(
    limit: int = Query(default=JOURNAL_LIMITE_DEFAUT, ge=1, le=JOURNAL_LIMITE_MAX),
    tool_name: str | None = Query(default=None, min_length=1, max_length=64),
    db: Session = Depends(get_db),
    _user: User = Depends(gestion_agent),
):
    requete = select(AgentToolCall)
    comptes = select(AgentToolCall.decision, func.count()).group_by(AgentToolCall.decision)
    if tool_name:
        requete = requete.where(AgentToolCall.tool_name == tool_name)
        comptes = comptes.where(AgentToolCall.tool_name == tool_name)
    lignes = db.scalars(
        requete.order_by(AgentToolCall.created_at.desc(), AgentToolCall.id.desc()).limit(limit)
    ).all()
    return JournalOutils(
        items=[AppelOutil.model_validate(ligne, from_attributes=True) for ligne in lignes],
        decisions={decision: int(nombre) for decision, nombre in db.execute(comptes)},
    )


@router.put("/{tool_name}", response_model=OutilAgent, summary="Régler un outil de l'agent")
def regler_outil(
    tool_name: str,
    payload: OutilAgentReglage,
    db: Session = Depends(get_db),
    user: User = Depends(gestion_agent),
):
    if tool_name not in REGISTRY:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outil inconnu.")

    roles = [r for r in ROLES_DU_CHAT if r in payload.roles]   # sans doublon, ordre fixe
    ligne = db.get(AgentToolConfig, tool_name)
    if ligne is None:
        ligne = AgentToolConfig(tool_name=tool_name)
        db.add(ligne)
    ligne.enabled = payload.enabled
    ligne.roles = roles
    ligne.max_calls_per_hour = payload.max_calls_per_hour
    ligne.updated_by_email = user.email

    record_admin_audit_event(
        db,
        actor_user_id=user.id,
        actor_email=user.email,
        action="agent_tool.updated",
        description=(
            f"Outil de l'agent « {tool_name} » : "
            f"{'actif' if payload.enabled else 'désactivé'}, "
            f"rôles {', '.join(roles) or 'aucun'}, "
            f"{payload.max_calls_per_hour} appels par heure."
        ),
    )
    db.commit()
    db.refresh(ligne)
    return _outil(tool_name, ligne)

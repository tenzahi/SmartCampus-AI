"""Routes d'authentification Epic 23."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.core.dependencies import get_current_user, oauth2_scheme, require_admin
from app.db.models import AdminAuditEvent, User
from app.db.session import get_db
from app.schemas.auth import Token, UserRegister
from app.services.auth_service import authenticate_user, register_user
from app.core.security import decode_access_token
from app.db.redis_client import get_redis
from redis import Redis
from app.services.audit_service import record_admin_audit_event


router = APIRouter(prefix="/api/auth", tags=["authentification"])
admin_router = APIRouter(prefix="/api/admin", tags=["administration"])
users_router = APIRouter(prefix="/api/users", tags=["utilisateurs"])


class AdminRoleUpdate(BaseModel):
    role: str


class AdminStatusUpdate(BaseModel):
    is_active: bool


class AdminUserCreate(BaseModel):
    email: str
    password: str
    full_name: str | None = None
    role: str = "responsable_nau"


class AdminAuditEventRead(BaseModel):
    id: int
    actor_email: str
    action: str
    target_email: str | None
    description: str
    details: dict[str, str] | None
    status: str
    created_at: datetime


class AdminAuditEventPage(BaseModel):
    items: list[AdminAuditEventRead]
    total: int
    page: int
    page_size: int
    total_pages: int


def _public_audit_details(event: AdminAuditEvent) -> dict[str, str] | None:
    allowed_fields = {
        "user.created": {"role"},
        "user.role_changed": {"from_role", "to_role"},
    }.get(event.action)
    if allowed_fields is None or not isinstance(event.details, dict):
        return None
    if set(event.details) != allowed_fields:
        return None
    allowed_roles = {
        "candidate",
        "responsable_nau",
        "admin",
    }
    if any(
        not isinstance(value, str) or value not in allowed_roles
        for value in event.details.values()
    ):
        return None
    return {key: event.details[key] for key in allowed_fields}


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    summary="Créer un compte candidat",
)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    try:
        user = register_user(
            db,
            payload.email,
            payload.password,
            payload.full_name,
        )
        return {"message": "Compte créé avec succès", "user_id": user.id}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/login",
    response_model=Token,
    summary="Se connecter et obtenir un JWT",
)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    try:
        # OAuth2 utilise le champ « username » pour l'email.
        result = authenticate_user(db, form_data.username, form_data.password)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    user = result["user"]
    if user["role"] == "admin":
        record_admin_audit_event(
            db,
            actor_user_id=user["id"],
            actor_email=user["email"],
            action="auth.login",
            description="Connexion administrateur réussie.",
        )
        db.commit()
    return result


@router.get(
    "/me",
    summary="Récupérer l'utilisateur connecté",
)
def get_me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "role": current_user.role,
        "full_name": current_user.full_name,
    }


@router.post("/logout", summary="Fermer la session courante")
def logout(
    token: str = Depends(oauth2_scheme),
    redis: Redis = Depends(get_redis),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    payload = decode_access_token(token)
    jti = payload.get("jti") if payload else None
    if jti:
        exp = payload.get("exp")
        ttl = 3600
        if isinstance(exp, int):
            import time
            ttl = max(1, exp - int(time.time()))
        try:
            redis.setex(f"revoked_jwt:{jti}", ttl, "1")
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Impossible d'invalider la session pour le moment.",
            )
    if current_user.role == "admin":
        record_admin_audit_event(
            db,
            actor_user_id=current_user.id,
            actor_email=current_user.email,
            action="auth.logout",
            description="Déconnexion administrateur réussie.",
        )
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "La session a été invalidée, mais l'événement d'audit "
                    "n'a pas pu être enregistré."
                ),
            ) from exc
    return {"message": "Déconnexion réussie", "invalidated": True}


@users_router.get("/me", summary="Récupérer le profil connecté")
def get_users_me(current_user: User = Depends(get_current_user)):
    return get_me(current_user)


@admin_router.get("/users")
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    users = db.scalars(select(User).order_by(User.id.asc())).all()
    return [
        {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "is_active": user.is_active,
        }
        for user in users
    ]


@admin_router.get(
    "/audit-events",
    response_model=AdminAuditEventPage,
    summary="Consulter le journal d'audit administratif",
)
def list_admin_audit_events(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    action: str | None = Query(default=None, min_length=1, max_length=64),
    status_filter: Literal["success", "failure"] | None = Query(
        default=None,
        alias="status",
    ),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    actor_email: str | None = Query(
        default=None,
        min_length=1,
        max_length=255,
        description="Adresse email exacte de l'administrateur (insensible à la casse).",
    ),
    target_email: str | None = Query(
        default=None,
        min_length=1,
        max_length=255,
        description="Adresse email exacte de l'utilisateur concerné (insensible à la casse).",
    ),
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_admin),
):
    if date_from is not None and (
        date_from.tzinfo is None or date_from.utcoffset() is None
    ):
        raise HTTPException(
            status_code=422,
            detail="date_from doit inclure un fuseau horaire.",
        )
    if date_to is not None and (
        date_to.tzinfo is None or date_to.utcoffset() is None
    ):
        raise HTTPException(
            status_code=422,
            detail="date_to doit inclure un fuseau horaire.",
        )
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=422,
            detail="date_from doit être antérieure ou égale à date_to.",
        )

    filters = []
    if action is not None:
        filters.append(AdminAuditEvent.action == action)
    if status_filter is not None:
        filters.append(AdminAuditEvent.status == status_filter)
    if date_from is not None:
        filters.append(AdminAuditEvent.created_at >= date_from)
    if date_to is not None:
        filters.append(AdminAuditEvent.created_at <= date_to)
    if actor_email is not None:
        filters.append(
            func.lower(AdminAuditEvent.actor_email) == actor_email.strip().lower()
        )
    if target_email is not None:
        filters.append(
            func.lower(AdminAuditEvent.target_email) == target_email.strip().lower()
        )

    total = db.scalar(
        select(func.count())
        .select_from(AdminAuditEvent)
        .where(*filters)
    ) or 0
    events = db.scalars(
        select(AdminAuditEvent)
        .where(*filters)
        .order_by(
            AdminAuditEvent.created_at.desc(),
            AdminAuditEvent.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return AdminAuditEventPage(
        items=[
            AdminAuditEventRead(
                id=event.id,
                actor_email=event.actor_email,
                action=event.action,
                target_email=event.target_email,
                description=event.description,
                details=_public_audit_details(event),
                status=event.status,
                created_at=event.created_at,
            )
            for event in events
        ],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size,
    )


@admin_router.post("/users", status_code=status.HTTP_201_CREATED)
def create_managed_user(
    payload: AdminUserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    if payload.role not in {"responsable_nau", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Le rôle doit être responsable_nau ou admin.",
        )
    try:
        user = register_user(
            db,
            payload.email,
            payload.password,
            payload.full_name or "",
            commit=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    user.role = payload.role
    record_admin_audit_event(
        db,
        actor_user_id=current_user.id,
        actor_email=current_user.email,
        action="user.created",
        description=f"Compte créé pour {user.email}.",
        target_user_id=user.id,
        target_email=user.email,
        details={"role": user.role},
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Cet email est déjà utilisé.",
        ) from exc
    db.refresh(user)
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
    }


@admin_router.patch("/users/{user_id}/role")
def update_user_role(
    user_id: int,
    payload: AdminRoleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Un administrateur ne peut pas modifier son propre rôle.",
        )
    if payload.role not in {"candidate", "responsable_nau", "admin"}:
        raise HTTPException(status_code=400, detail="Rôle métier invalide.")
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    previous_role = user.role
    user.role = payload.role
    if previous_role != user.role:
        record_admin_audit_event(
            db,
            actor_user_id=current_user.id,
            actor_email=current_user.email,
            action="user.role_changed",
            description=f"Rôle modifié pour {user.email}.",
            target_user_id=user.id,
            target_email=user.email,
            details={"from_role": previous_role, "to_role": user.role},
        )
    db.commit()
    db.refresh(user)
    return {"id": user.id, "role": user.role}


@admin_router.patch("/users/{user_id}/status")
def update_user_status(
    user_id: int,
    payload: AdminStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    previous_status = user.is_active
    user.is_active = payload.is_active
    if previous_status != user.is_active:
        action = "user.reactivated" if user.is_active else "user.deactivated"
        description = (
            f"Compte réactivé pour {user.email}."
            if user.is_active
            else f"Compte désactivé pour {user.email}."
        )
        record_admin_audit_event(
            db,
            actor_user_id=current_user.id,
            actor_email=current_user.email,
            action=action,
            description=description,
            target_user_id=user.id,
            target_email=user.email,
        )
    db.commit()
    db.refresh(user)
    return {"id": user.id, "is_active": user.is_active}

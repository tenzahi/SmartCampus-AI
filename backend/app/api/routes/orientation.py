"""Routes d'orientation personnalisée (SA-87)."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import require_candidate
from app.db.models import Conversation, ConversationProfile, GuestSession, User
from app.db.session import get_db
from app.schemas.orientation import CandidateOrientationProfile, ChatProfilePrefill, OrientationRequest, OrientationResponse
from app.services.orientation_service import recommend

router = APIRouter(prefix="/api/orientation", tags=["orientation"])


@router.get("/profile", response_model=CandidateOrientationProfile)
def get_orientation_profile(current_user: User = Depends(require_candidate)):
    """Retourne uniquement le profil d'orientation du candidat authentifié."""
    return current_user.orientation_profile or {}


@router.put("/profile", response_model=CandidateOrientationProfile)
def save_orientation_profile(
    payload: CandidateOrientationProfile,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    current_user.orientation_profile = payload.model_dump()
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return current_user.orientation_profile


@router.post("/recommendations", response_model=OrientationResponse)
def get_recommendations(
    payload: OrientationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    """Recommandations fondées sur le catalogue réel ; le profil n'est pas conservé."""
    saved = current_user.orientation_profile or {}
    merged = payload.model_copy(update={
        key: value if value is not None else saved.get(key)
        for key, value in saved.items()
    })
    return recommend(db, merged)


@router.get("/chat-profile", response_model=ChatProfilePrefill)
def get_chat_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    """Informations déjà recueillies par l'assistant dans les conversations rattachées au compte."""
    row = db.execute(
        select(ConversationProfile.profile_json, Conversation.id)
        .join(Conversation, Conversation.id == ConversationProfile.conversation_id)
        .join(GuestSession, GuestSession.id == Conversation.guest_session_id)
        .where(GuestSession.claimed_by == current_user.id, GuestSession.status == "claimed")
        .order_by(Conversation.updated_at.desc())
        .limit(1)
    ).first()
    if row is None or not isinstance(row[0], dict):
        return ChatProfilePrefill(available=False)
    profile = row[0]
    section = profile.get("bac_section")
    interests = profile.get("interets") or []
    moyenne = profile.get("moyenne")
    if not (section or interests or moyenne is not None):
        return ChatProfilePrefill(available=False)
    return ChatProfilePrefill(
        available=True,
        diplome=f"Baccalauréat {section}" if section else None,
        domaine_souhaite=", ".join(interests) if interests else None,
        moyenne=moyenne,
        source_conversation_id=str(row[1]),
    )

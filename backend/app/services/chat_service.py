from datetime import datetime, timedelta, timezone
import secrets
from uuid import UUID

from redis import Redis
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Conversation, ConversationProfile, GuestSession, Message, User
from app.services.guest_session_service import (
    hash_token,
    is_guest_session_expired,
    validate_guest_session,
    validate_claimed_guest_session,
)
from app.services.conversation_memory import (
    get_cached_profile,
    get_context,
    get_or_restore_context,
    push_message,
    set_profile,
)
from app.services.llm_client import LLMUnavailableError
import app.agent  # noqa: F401  (enregistre les outils dans le registre)
from app.agent.orchestrator import run_agent
from app.agent.registry import ToolContext
from app.services.rag_client import extract_clarification_questions, sources_from_answer
from app.services.profile_extractor import extract_profile_updates, merge_profile


class ChatMessageLimitExceeded(Exception):
    """Raised when a visitor session has consumed its user-message quota."""


def update_candidate_profile(
    db: Session,
    redis: Redis,
    conversation_id: UUID,
    message: str,
    first_message: bool = False,
) -> dict:
    """Met à jour le profil du candidat avec les informations de son message et le renvoie (SA-37)."""
    cached_profile = get_cached_profile(redis, str(conversation_id))
    stored_profile = db.get(ConversationProfile, conversation_id)
    if stored_profile is not None and isinstance(stored_profile.profile_json, dict):
        profile = dict(stored_profile.profile_json)
    else:
        profile = cached_profile or {}

    profile = merge_profile(profile, extract_profile_updates(message))
    if first_message:
        profile["status"] = "en_cours_d_orientation"

    if stored_profile is None:
        stored_profile = ConversationProfile(
            conversation_id=conversation_id,
            profile_json=profile,
        )
        db.add(stored_profile)
    else:
        stored_profile.profile_json = profile
    db.commit()
    set_profile(redis, str(conversation_id), profile)
    return profile


def generate_answer(
    context: list[dict],
    profile: dict | None,
    tool_context: ToolContext | None = None,
) -> str:
    """Réponse de l'assistant (SA-62) : l'agent répond seul ou appelle des outils."""
    return run_agent(context, tool_context or ToolContext(db=None), profile)


def handle_chat_message(
    db: Session, 
    redis: Redis, 
    guest_session_id: str, 
    token: str, 
    message: str,
    candidate_id: int | None = None,
) -> dict:
    
    # 1. Vérifier la session
    session = (
        validate_claimed_guest_session(db, guest_session_id, token, candidate_id)
        if candidate_id is not None
        else validate_guest_session(db, guest_session_id, token)
    )
    if not session:
        raise ValueError("Session invalide ou expirée")

    locked_session = db.scalar(
        select(GuestSession)
        .where(GuestSession.id == session.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked_session is None:
        raise ValueError("Session invalide ou expirée")
    session = locked_session
    if (
        is_guest_session_expired(session.expires_at)
        or not secrets.compare_digest(session.guest_token_hash, hash_token(token))
    ):
        raise ValueError("Session invalide ou expirée")
    if candidate_id is None and session.status != "active":
        raise ValueError("Session invalide ou expirée")
    if candidate_id is not None and (
        session.status != "claimed" or session.claimed_by != candidate_id
    ):
        raise ValueError("Session invalide ou expirée")

    # 2. Trouver ou créer la conversation en base de données
    conv = db.scalar(
        select(Conversation).where(Conversation.guest_session_id == session.id)
    )

    if not conv:
        conv = Conversation(guest_session_id=session.id, title=message[:50])
        db.add(conv)
        db.flush()

    conv_id_str = str(conv.id)
    prior_context = get_or_restore_context(db, redis, conv.id)

    user_message_count = db.scalar(
        select(func.count())
        .select_from(Message)
        .where(
            Message.conversation_id == conv.id,
            Message.role == "user",
        )
    ) or 0
    if user_message_count >= settings.guest_session_max_messages:
        raise ChatMessageLimitExceeded(
            "La limite de messages pour cette session est atteinte."
        )

    # 3. Sauvegarder le message de l'utilisateur (Redis + PostgreSQL)
    push_message(redis, conv_id_str, "user", message)
    db_message = Message(conversation_id=conv.id, role="user", content=message)
    db.add(db_message)
    activity_time = datetime.now(timezone.utc)
    session.last_activity_at = activity_time
    session.expires_at = activity_time + timedelta(
        hours=settings.guest_session_ttl_hours
    )
    conv.updated_at = activity_time
    db.commit()

    # 4. Récupérer la mémoire : messages récents + profil du candidat (SA-37)
    context = get_context(redis, conv_id_str)
    profile = update_candidate_profile(
        db,
        redis,
        conv.id,
        message,
        first_message=not prior_context,
    )
    if candidate_id is not None:
        candidate = db.get(User, candidate_id)
        saved_profile = candidate.orientation_profile if candidate else None
        if isinstance(saved_profile, dict):
            # The saved candidate profile is the baseline; facts from this
            # conversation take precedence when the candidate has updated them.
            profile = {**saved_profile, **profile}

    # 5. Réponse via l'agent SA-62. La recherche documentaire SA-83 est un
    # outil de l'agent et ne remplace ni son garde ni ses autres outils.
    tool_context = ToolContext(
        db=db,
        redis=redis,
        conv_id=conv_id_str,
        role="candidate" if candidate_id is not None else "visiteur",
        profile=profile,
        rag_passages=[],
    )
    degraded = False
    try:
        answer = generate_answer(context, profile, tool_context=tool_context)
    except LLMUnavailableError:
        answer = "Désolé, je ne peux pas répondre pour le moment. Réessayez dans quelques instants."
        degraded = True
    passages = tool_context.rag_passages or []
    sources = sources_from_answer(answer, passages)
    clarification_questions = [] if degraded else extract_clarification_questions(answer)

    # 6. Garder le texte complet dans Redis et persister les métadonnées SA-83
    # dans PostgreSQL pour l'historique candidat.
    push_message(redis, conv_id_str, "assistant", answer)
    db_reply = Message(
        conversation_id=conv.id,
        role="assistant",
        content=answer,
        metadata_={
            "sources": sources,
            "clarification_questions": clarification_questions,
            "degraded": degraded,
            "rag_used": bool(passages),
        },
    )
    db.add(db_reply)
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(db_reply)

    return {
        "conversation_id": conv_id_str,
        "answer": answer,
        "context_size": len(context),
        "assistant_message_id": db_reply.id,
        "sources": sources,
        "rag_used": bool(passages),
        "needs_clarification": bool(clarification_questions),
        "clarification_questions": clarification_questions,
        "degraded": degraded,
    }

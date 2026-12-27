import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import require_candidate
from app.db.models import Conversation, Message, MessageFeedback, User
from app.db.session import get_db


router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def _assistant_extras(message: Message) -> dict:
    """Return SA-83 metadata for assistant messages only."""
    if message.role != "assistant":
        return {}
    meta = message.metadata_ if isinstance(message.metadata_, dict) else {}
    return {
        "sources": meta.get("sources") or [],
        "clarification_questions": meta.get("clarification_questions") or [],
        "degraded": bool(meta.get("degraded", False)),
    }


def _display_title(title: str | None, first_user_message: str | None) -> str | None:
    if title and title.strip():
        return title
    if first_user_message:
        normalized = " ".join(first_user_message.split())
        return normalized[:200] or None
    return None


@router.get("")
def list_my_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    conversations = db.scalars(
        select(Conversation)
        .where(Conversation.candidate_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
    ).all()
    conversation_ids = [conversation.id for conversation in conversations]
    first_messages: dict[uuid.UUID, str] = {}
    if conversation_ids:
        first_message_content = (
            select(Message.content)
            .where(
                Message.conversation_id == Conversation.id,
                Message.role == "user",
            )
            .order_by(Message.created_at.asc(), Message.id.asc())
            .limit(1)
            .correlate(Conversation)
            .scalar_subquery()
        )
        first_messages = {
            conversation_id: content
            for conversation_id, content in db.execute(
                select(Conversation.id, first_message_content).where(
                    Conversation.id.in_(conversation_ids)
                )
            ).all()
            if content is not None
        }

    return [
        {
            "id": str(conversation.id),
            "title": _display_title(
                conversation.title,
                first_messages.get(conversation.id),
            ),
            "created_at": conversation.created_at,
            "updated_at": conversation.updated_at,
        }
        for conversation in conversations
    ]


@router.get("/{conversation_id}")
def get_my_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    try:
        conversation_uuid = uuid.UUID(conversation_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=404, detail="Conversation introuvable")

    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_uuid,
            Conversation.candidate_id == current_user.id,
        )
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation introuvable")

    messages = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.asc(), Message.id.asc())
    ).all()

    feedback_by_message_id: dict[int, MessageFeedback] = {}
    assistant_message_ids = [m.id for m in messages if m.role == "assistant"]
    if assistant_message_ids:
        feedbacks = db.scalars(
            select(MessageFeedback).where(
                MessageFeedback.message_id.in_(assistant_message_ids),
                MessageFeedback.user_id == current_user.id,
            )
        ).all()
        feedback_by_message_id = {fb.message_id: fb for fb in feedbacks}

    return {
        "id": str(conversation.id),
        "title": _display_title(
            conversation.title,
            next(
                (
                    message.content
                    for message in messages
                    if message.role == "user"
                ),
                None,
            ),
        ),
        "messages": [
            {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "created_at": message.created_at,
                "feedback": (
                    {
                        "rating": feedback_by_message_id[message.id].rating,
                        "reason_code": feedback_by_message_id[message.id].reason_code,
                        "comment": feedback_by_message_id[message.id].comment,
                    }
                    if message.id in feedback_by_message_id
                    else None
                ),
                **_assistant_extras(message),
            }
            for message in messages
        ],
    }

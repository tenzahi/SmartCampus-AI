from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Conversation, FeedbackAnalysisItem, Message, MessageFeedback
from app.schemas.feedback_analysis import PreparedContextMessage, PreparedFeedbackItem

MAX_CONTEXT_MESSAGES = 2
MAX_ASSISTANT_CHARS = 800
MAX_CONTEXT_CHARS = 400
MAX_COMMENT_CHARS = 300


@dataclass
class PreparedBatch:
    eligible: list[PreparedFeedbackItem]
    skipped: list[dict]
    total_negative: int


def _normalize_text(value: str | None, *, limit: int) -> str:
    text = (value or "").strip()
    if len(text) > limit:
        return text[:limit].rstrip()
    return text


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def compute_feedback_content_hash(
    *,
    feedback_id: int,
    reason_code: str | None,
    candidate_comment: str | None,
    assistant_message: str,
    conversation_context: list[dict],
) -> str:
    payload = {
        "feedback_id": feedback_id,
        "reason_code": reason_code or "",
        "candidate_comment": _normalize_text(candidate_comment, limit=MAX_COMMENT_CHARS),
        "assistant_message": _normalize_text(assistant_message, limit=MAX_ASSISTANT_CHARS),
        "conversation_context": [
            {
                "role": str(item.get("role", "")),
                "content": _normalize_text(str(item.get("content", "")), limit=MAX_CONTEXT_CHARS),
            }
            for item in conversation_context[:MAX_CONTEXT_MESSAGES]
        ],
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _latest_successful_hashes(db: Session, feedback_ids: list[int]) -> dict[int, str]:
    if not feedback_ids:
        return {}
    rows = db.execute(
        select(FeedbackAnalysisItem)
        .where(
            FeedbackAnalysisItem.source_feedback_id.in_(feedback_ids),
            FeedbackAnalysisItem.status == "analyzed",
        )
        .order_by(FeedbackAnalysisItem.source_feedback_id.asc(), FeedbackAnalysisItem.created_at.desc(), FeedbackAnalysisItem.id.desc())
    ).scalars().all()
    latest: dict[int, str] = {}
    for row in rows:
        if row.source_feedback_id not in latest:
            latest[row.source_feedback_id] = row.source_content_hash
    return latest


def _load_previous_context_messages(db: Session, *, conversation_id, assistant_message: Message) -> list[PreparedContextMessage]:
    # Load the conversation messages in stable chronological order and select the
    # messages strictly before the evaluated one in Python. The "strictly before"
    # predicate (created_at, then id as tie-break) is DB-agnostic and immune to
    # backend-specific datetime string rendering (e.g. SQLite second-resolution
    # CURRENT_TIMESTAMP vs. SQLAlchemy bound parameter format).
    rows = db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc(), Message.id.asc())
    ).scalars().all()
    anchor = (assistant_message.created_at, assistant_message.id)
    previous = [row for row in rows if (row.created_at, row.id) < anchor]
    selected = previous[-MAX_CONTEXT_MESSAGES:]
    context = [
        PreparedContextMessage(role=row.role, content=_normalize_text(row.content, limit=MAX_CONTEXT_CHARS))
        for row in selected
        if row.content and row.content.strip()
    ]
    return context[-MAX_CONTEXT_MESSAGES:]


def prepare_negative_feedback_batch(
    db: Session,
    *,
    max_feedbacks: int = 20,
    force: bool = False,
) -> PreparedBatch:
    rows = db.execute(
        select(MessageFeedback, Message, Conversation)
        .join(Message, Message.id == MessageFeedback.message_id)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(MessageFeedback.rating == "not_useful")
        .order_by(MessageFeedback.updated_at.asc(), MessageFeedback.id.asc())
    ).all()

    feedback_ids = [fb.id for fb, _msg, _conv in rows]
    latest_hashes = {} if force else _latest_successful_hashes(db, feedback_ids)

    eligible: list[PreparedFeedbackItem] = []
    skipped: list[dict] = []

    for feedback, message, conversation in rows:
        if message.role != "assistant":
            skipped.append({"feedback_id": feedback.id, "reason": "message_not_assistant"})
            continue
        if conversation.id != message.conversation_id:
            skipped.append({"feedback_id": feedback.id, "reason": "conversation_mismatch"})
            continue
        if not feedback.reason_code:
            skipped.append({"feedback_id": feedback.id, "reason": "missing_reason_code"})
            continue
        if not (message.content or "").strip():
            skipped.append({"feedback_id": feedback.id, "reason": "empty_assistant_message"})
            continue

        context_messages = _load_previous_context_messages(db, conversation_id=conversation.id, assistant_message=message)
        payload = PreparedFeedbackItem(
            feedback_id=feedback.id,
            message_id=message.id,
            conversation_id=str(conversation.id),
            feedback_user_id=feedback.user_id,
            reason_code=feedback.reason_code,
            candidate_comment=_normalize_text(feedback.comment, limit=MAX_COMMENT_CHARS) or None,
            assistant_message=_normalize_text(message.content, limit=MAX_ASSISTANT_CHARS),
            conversation_context=context_messages,
            source_feedback_updated_at=feedback.updated_at,
            source_content_hash="",  # filled below
        )
        content_hash = compute_feedback_content_hash(
            feedback_id=feedback.id,
            reason_code=payload.reason_code,
            candidate_comment=payload.candidate_comment,
            assistant_message=payload.assistant_message,
            conversation_context=[m.model_dump() for m in payload.conversation_context],
        )
        payload.source_content_hash = content_hash

        previous_hash = latest_hashes.get(feedback.id)
        if previous_hash and previous_hash == content_hash:
            skipped.append({"feedback_id": feedback.id, "reason": "unchanged_already_analyzed"})
            continue

        eligible.append(payload)
        if len(eligible) >= max_feedbacks:
            break

    return PreparedBatch(eligible=eligible, skipped=skipped, total_negative=len(rows))

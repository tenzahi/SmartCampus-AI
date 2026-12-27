from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Conversation, Message, MessageFeedback, User
from app.schemas.feedback import MessageFeedbackUpsert


class FeedbackNotFoundError(ValueError):
    pass


class FeedbackForbiddenError(ValueError):
    pass


def _get_owned_assistant_message(db: Session, *, message_id: int, user: User) -> Message:
    row = db.execute(
        select(Message, Conversation)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Message.id == message_id)
    ).first()
    if row is None:
        raise FeedbackNotFoundError("Message introuvable.")

    message, conversation = row
    if conversation.candidate_id != user.id:
        # Ne pas divulguer l'existence du message.
        raise FeedbackNotFoundError("Message introuvable.")
    if message.role != "assistant":
        raise FeedbackForbiddenError("Seules les reponses de l'assistant peuvent etre evaluees.")
    return message


def get_feedback_for_message(db: Session, *, message_id: int, user_id: int) -> MessageFeedback | None:
    return db.scalar(
        select(MessageFeedback).where(
            MessageFeedback.message_id == message_id,
            MessageFeedback.user_id == user_id,
        )
    )


def upsert_message_feedback(
    db: Session,
    *,
    message_id: int,
    user: User,
    payload: MessageFeedbackUpsert,
) -> MessageFeedback:
    _get_owned_assistant_message(db, message_id=message_id, user=user)

    feedback = get_feedback_for_message(db, message_id=message_id, user_id=user.id)
    if feedback is None:
        feedback = MessageFeedback(
            message_id=message_id,
            user_id=user.id,
            rating=payload.rating,
            reason_code=payload.reason_code,
            comment=payload.comment,
        )
        db.add(feedback)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            # Course condition: un feedback a ete cree entre-temps, on met a jour.
            feedback = get_feedback_for_message(db, message_id=message_id, user_id=user.id)
            if feedback is None:
                raise
            feedback.rating = payload.rating
            feedback.reason_code = payload.reason_code
            feedback.comment = payload.comment
            db.add(feedback)
            db.commit()
    else:
        feedback.rating = payload.rating
        feedback.reason_code = payload.reason_code
        feedback.comment = payload.comment
        db.add(feedback)
        db.commit()

    db.refresh(feedback)
    return feedback

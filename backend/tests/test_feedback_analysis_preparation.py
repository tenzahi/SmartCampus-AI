from datetime import datetime, timedelta, timezone
import uuid

from app.db.models import Conversation, GuestSession, Message, MessageFeedback, User
from app.services.feedback_analysis_preparation_service import (
    compute_feedback_content_hash,
    prepare_negative_feedback_batch,
)
from app.services.feedback_analysis_service import create_analysis_run, execute_analysis_run
from app.schemas.feedback_analysis import FeedbackAnalysisRunCreate


def _build_user(email: str) -> User:
    return User(email=email, password_hash="x", full_name=email.split('@')[0], role="candidate", is_active=True)


def _seed_conversation(db, user: User):
    session = GuestSession(
        id=uuid.uuid4(),
        guest_token_hash="hash",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        status="claimed",
        claimed_by=user.id,
        claimed_at=datetime.now(timezone.utc),
    )
    db.add(session)
    db.flush()
    conv = Conversation(id=uuid.uuid4(), guest_session_id=session.id, candidate_id=user.id, title="Conv")
    db.add(conv)
    db.flush()
    m1 = Message(conversation_id=conv.id, role="user", content="Question 1")
    m2 = Message(conversation_id=conv.id, role="assistant", content="R?ponse 1")
    m3 = Message(conversation_id=conv.id, role="user", content="Question 2")
    m4 = Message(conversation_id=conv.id, role="assistant", content="R?ponse 2 ?valu?e")
    db.add_all([m1, m2, m3, m4])
    db.flush()
    fb = MessageFeedback(
        message_id=m4.id,
        user_id=user.id,
        rating="not_useful",
        reason_code="incorrect",
        comment="Pas correct",
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    db.refresh(m4)
    return conv, [m1, m2, m3, m4], fb


def test_prepare_negative_feedback_batch_selects_only_not_useful_and_context(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _build_user("prep@example.com")
        db.add(user)
        db.commit()
        db.refresh(user)
        conv, msgs, fb = _seed_conversation(db, user)

        # useful feedback should be ignored
        useful_fb = MessageFeedback(message_id=msgs[1].id, user_id=user.id, rating="useful", reason_code=None, comment=None)
        db.add(useful_fb)
        db.commit()

        batch = prepare_negative_feedback_batch(db, max_feedbacks=20, force=False)
        assert batch.total_negative == 1
        assert len(batch.eligible) == 1
        item = batch.eligible[0]
        assert item.feedback_id == fb.id
        assert item.message_id == msgs[3].id
        assert item.conversation_id == str(conv.id)
        assert item.reason_code == "incorrect"
        assert item.candidate_comment == "Pas correct"
        # context should be max 2 previous messages in chronological order
        assert [m.role for m in item.conversation_context] == ["assistant", "user"]
        assert [m.content for m in item.conversation_context] == ["R?ponse 1", "Question 2"]
        assert len(item.source_content_hash) == 64


def test_prepare_negative_feedback_batch_dedup_and_reanalysis_after_update(sqlite_sessions, monkeypatch):
    with sqlite_sessions() as db:
        user = _build_user("prep2@example.com")
        db.add(user)
        db.commit()
        db.refresh(user)
        _conv, _msgs, fb = _seed_conversation(db, user)

        # mock LLM to mark analyzed and create a successful analysis item
        from app.services import feedback_analysis_service

        def fake_analyze_feedback_batch(items):
            from app.schemas.feedback_analysis import LLMFeedbackAnalysisResponse
            return LLMFeedbackAnalysisResponse.model_validate({
                "items": [{
                    "feedback_id": items[0].feedback_id,
                    "category": "incorrect_information",
                    "problem_summary": "Info incorrecte.",
                    "improvement_suggestion": "Verifier les sources."
                }],
                "global_summary": "R?sum?",
                "global_recommendations": ["Rec1"],
                "recurring_problems": [{"category":"incorrect_information","count":1,"summary":"s","recommended_action":"a"}]
            })

        monkeypatch.setattr(feedback_analysis_service, "analyze_feedback_batch", fake_analyze_feedback_batch)
        monkeypatch.setattr("app.services.feedback_analysis_service.analyze_feedback_batch", fake_analyze_feedback_batch)

        # execute run to create analyzed history
        from app.services.feedback_analysis_service import SessionLocal as _SL
        # use the same DB session by directly creating run and calling helper pieces through execute path is harder with SessionLocal;
        # instead simulate by inserting analyzed item manually via service execution in isolated DB context is complex.
        # Simpler: call prepare before/after manual analyzed item creation.
        batch1 = prepare_negative_feedback_batch(db, max_feedbacks=20, force=False)
        assert len(batch1.eligible) == 1
        item = batch1.eligible[0]

        # Insert analyzed history row manually
        from app.db.models import FeedbackAnalysisItem, FeedbackAnalysisRun
        run = FeedbackAnalysisRun(status="completed", model_name="gemma4:e4b", prompt_version="fb02-v1")
        db.add(run)
        db.flush()
        db.add(FeedbackAnalysisItem(
            run_id=run.id,
            feedback_id=fb.id,
            message_id=item.message_id,
            conversation_id=uuid.UUID(item.conversation_id),
            source_feedback_id=fb.id,
            source_message_id=item.message_id,
            source_conversation_id=item.conversation_id,
            status="analyzed",
            reason_code=item.reason_code,
            candidate_comment=item.candidate_comment,
            assistant_message_content=item.assistant_message,
            context_messages_json=[m.model_dump() for m in item.conversation_context],
            source_feedback_updated_at=item.source_feedback_updated_at,
            source_content_hash=item.source_content_hash,
            ai_category="incorrect_information",
            problem_summary="x",
            improvement_suggestion="y",
        ))
        db.commit()

        batch2 = prepare_negative_feedback_batch(db, max_feedbacks=20, force=False)
        assert len(batch2.eligible) == 0
        assert any(s["reason"] == "unchanged_already_analyzed" for s in batch2.skipped)

        # modify feedback => hash changes => eligible again
        fb.comment = "Pas correct du tout"
        fb.updated_at = datetime.now(timezone.utc) + timedelta(seconds=5)
        db.add(fb)
        db.commit()

        batch3 = prepare_negative_feedback_batch(db, max_feedbacks=20, force=False)
        assert len(batch3.eligible) == 1
        assert batch3.eligible[0].candidate_comment == "Pas correct du tout"

from datetime import datetime, timedelta, timezone
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.feedback_analysis import router as feedback_analysis_router
from app.api.routes.feedbacks import router as feedbacks_router
from app.core.dependencies import get_current_user, require_role
from app.core.security import get_password_hash
from app.db.models import Conversation, FeedbackAnalysisItem, FeedbackAnalysisRun, GuestSession, Message, MessageFeedback, User
from app.db.session import get_db
from app.schemas.feedback_analysis import LLMFeedbackAnalysisResponse
from app.services import feedback_analysis_service


def _build_user(email: str, full_name: str, *, role: str) -> User:
    return User(email=email, password_hash=get_password_hash("password123"), full_name=full_name, role=role, is_active=True)


def _seed_negative_feedback(db, owner: User):
    session = GuestSession(
        id=uuid.uuid4(), guest_token_hash="hash", expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        status="claimed", claimed_by=owner.id, claimed_at=datetime.now(timezone.utc)
    )
    db.add(session)
    db.flush()
    conv = Conversation(id=uuid.uuid4(), guest_session_id=session.id, candidate_id=owner.id, title="Conv")
    db.add(conv)
    db.flush()
    m1 = Message(conversation_id=conv.id, role="user", content="Question")
    m2 = Message(conversation_id=conv.id, role="assistant", content="R?ponse fausse")
    db.add_all([m1, m2])
    db.flush()
    fb = MessageFeedback(message_id=m2.id, user_id=owner.id, rating="not_useful", reason_code="incorrect", comment="Pas bon")
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return fb


def _build_app(db_session, user: User):
    app = FastAPI()
    app.include_router(feedback_analysis_router)
    app.include_router(feedbacks_router)

    def _db_override():
        yield db_session

    app.dependency_overrides[get_db] = _db_override
    app.dependency_overrides[get_current_user] = lambda: user
    # role dependency is evaluated by route itself via require_role; keep normal behavior by not overriding it.
    return app


def test_feedback_analysis_run_requires_admin_or_responsable(sqlite_sessions):
    with sqlite_sessions() as db:
        candidate = _build_user("cand@example.com", "Cand", role="candidate")
        db.add(candidate)
        db.commit()
        db.refresh(candidate)
        app = _build_app(db, candidate)
        # include role dependency override behavior via actual require_role: candidate should be forbidden
        client = TestClient(app)
        resp = client.post("/api/admin/feedback-analyses/runs", json={"max_feedbacks": 10})
        assert resp.status_code == 403


def test_feedback_analysis_run_requires_authentication(sqlite_sessions):
    with sqlite_sessions() as db:
        app = FastAPI()
        app.include_router(feedback_analysis_router)

        def _db_override():
            yield db

        app.dependency_overrides[get_db] = _db_override
        # no auth override -> real dependency should reject
        client = TestClient(app)
        resp = client.post("/api/admin/feedback-analyses/runs", json={"max_feedbacks": 10})
        assert resp.status_code in {401, 403}


def test_feedback_analysis_manual_run_persists_results_and_hides_candidate_identity(sqlite_sessions, monkeypatch):
    with sqlite_sessions() as db:
        admin = _build_user("admin@example.com", "Admin", role="admin")
        candidate = _build_user("cand2@example.com", "Candidate Name", role="candidate")
        db.add_all([admin, candidate])
        db.commit()
        db.refresh(admin)
        db.refresh(candidate)
        fb = _seed_negative_feedback(db, candidate)

        def fake_analyze_feedback_batch(items):
            return LLMFeedbackAnalysisResponse.model_validate({
                "items": [{
                    "feedback_id": items[0].feedback_id,
                    "category": "incorrect_information",
                    "problem_summary": "La r?ponse contient une information incorrecte.",
                    "improvement_suggestion": "V?rifier la source officielle avant de r?pondre."
                }],
                "global_summary": "Probl?me principal: informations incorrectes.",
                "global_recommendations": ["Contr?ler les faits."],
                "recurring_problems": [{"category":"incorrect_information","count":1,"summary":"Infos incorrectes","recommended_action":"Contr?le factuel"}]
            })

        # run synchronously for test (bypass BackgroundTasks)
        monkeypatch.setattr(feedback_analysis_service, "analyze_feedback_batch", fake_analyze_feedback_batch)
        monkeypatch.setattr("app.services.feedback_analysis_llm_service.analyze_feedback_batch", fake_analyze_feedback_batch)

        app = _build_app(db, admin)
        # Prevent FastAPI BackgroundTasks from using real SessionLocal during this test.
        monkeypatch.setattr("app.api.routes.feedback_analysis.execute_analysis_run", lambda *args, **kwargs: None)
        client = TestClient(app)
        start = client.post("/api/admin/feedback-analyses/runs", json={"max_feedbacks": 10, "force": True})
        assert start.status_code == 200, start.text
        run_id = start.json()["id"]

        # execute manually in same test DB
        # patch SessionLocal used by service to return this same session context manager style
        class _Ctx:
            def __call__(self):
                return db
        # easier: call service directly on same DB by temporarily monkeypatching SessionLocal
        from contextlib import contextmanager
        @contextmanager
        def _session_scope():
            yield db
        monkeypatch.setattr(feedback_analysis_service, "SessionLocal", lambda: db)
        # execute_analysis_run closes db; prevent closing real test session
        db.close = lambda: None
        feedback_analysis_service.execute_analysis_run(run_id, max_feedbacks=10, force=True)

        detail = client.get(f"/api/admin/feedback-analyses/runs/{run_id}")
        assert detail.status_code == 200, detail.text
        payload = detail.json()
        assert payload["status"] in {"completed", "completed_with_errors"}
        assert payload["analyzed_count"] == 1
        assert payload["failed_count"] == 0
        assert payload["model_name"] == "gemma4:e4b"
        assert payload["items"][0]["source_feedback_id"] == fb.id
        assert payload["items"][0]["ai_category"] == "incorrect_information"
        # no candidate identity fields exposed
        dumped = str(payload)
        assert "cand2@example.com" not in dumped
        assert "Candidate Name" not in dumped

        runs = client.get("/api/admin/feedback-analyses/runs")
        assert runs.status_code == 200
        assert runs.json()["total"] >= 1


def test_feedback_analysis_run_marks_missing_item_as_failed(sqlite_sessions, monkeypatch):
    """Réponse LLM sans un feedback du lot → item persisté failed, run marqué failed."""
    with sqlite_sessions() as db:
        admin = _build_user("admin3@example.com", "Admin3", role="admin")
        candidate = _build_user("cand3@example.com", "Cand3", role="candidate")
        db.add_all([admin, candidate])
        db.commit()
        db.refresh(admin)
        db.refresh(candidate)
        fb = _seed_negative_feedback(db, candidate)

        def fake_analyze_feedback_batch(items):
            return LLMFeedbackAnalysisResponse.model_validate({
                "items": [],
                "global_summary": "Global",
                "global_recommendations": [],
                "recurring_problems": [],
            })

        monkeypatch.setattr(feedback_analysis_service, "analyze_feedback_batch", fake_analyze_feedback_batch)
        monkeypatch.setattr("app.services.feedback_analysis_llm_service.analyze_feedback_batch", fake_analyze_feedback_batch)
        monkeypatch.setattr("app.api.routes.feedback_analysis.execute_analysis_run", lambda *args, **kwargs: None)

        app = _build_app(db, admin)
        client = TestClient(app)
        start = client.post("/api/admin/feedback-analyses/runs", json={"max_feedbacks": 10, "force": True})
        assert start.status_code == 200, start.text
        run_id = start.json()["id"]

        monkeypatch.setattr(feedback_analysis_service, "SessionLocal", lambda: db)
        db.close = lambda: None
        feedback_analysis_service.execute_analysis_run(run_id, max_feedbacks=10, force=True)

        detail = client.get(f"/api/admin/feedback-analyses/runs/{run_id}")
        assert detail.status_code == 200, detail.text
        payload = detail.json()
        assert payload["status"] == "failed"
        assert payload["analyzed_count"] == 0
        assert payload["failed_count"] == 1
        item = payload["items"][0]
        assert item["status"] == "failed"
        assert item["source_feedback_id"] == fb.id
        assert "feedback manquant" in (item["error_message"] or "")


def test_feedback_analysis_prevents_concurrent_active_run(sqlite_sessions, monkeypatch):
    with sqlite_sessions() as db:
        admin = _build_user("admin2@example.com", "Admin2", role="admin")
        db.add(admin)
        db.commit()
        db.refresh(admin)

        # create active run
        db.add(FeedbackAnalysisRun(status="running", model_name="gemma4:e4b", prompt_version="fb02-v1"))
        db.commit()

        app = _build_app(db, admin)
        client = TestClient(app)
        resp = client.post("/api/admin/feedback-analyses/runs", json={"max_feedbacks": 5})
        assert resp.status_code == 409

from datetime import datetime, timedelta, timezone
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.dependencies import get_current_user, require_role
from app.core.security import get_password_hash
from app.db.models import Conversation, GuestSession, Message, MessageFeedback, User
from app.db.session import get_db
from app.api.routes.feedback_analytics import router as feedback_analytics_router


def _build_user(email: str, full_name: str, *, role: str) -> User:
    return User(
        email=email,
        password_hash=get_password_hash("password123"),
        full_name=full_name,
        role=role,
        is_active=True,
    )


def _seed_feedback_data(db, owner: User, *, with_dates: bool = True):
    """Seed feedback data for testing analytics."""
    # Create session and conversation
    session = GuestSession(
        id=uuid.uuid4(),
        guest_token_hash="hash",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        status="claimed",
        claimed_by=owner.id,
        claimed_at=datetime.now(timezone.utc),
    )
    db.add(session)
    db.flush()
    conv = Conversation(id=uuid.uuid4(), guest_session_id=session.id, candidate_id=owner.id, title="Conv")
    db.add(conv)
    db.flush()
    
    # Create messages and feedbacks
    messages_data = [
        ("Question 1", "Réponse 1"),
        ("Question 2", "Réponse 2"),
        ("Question 3", "Réponse 3"),
        ("Question 4", "Réponse 4"),
    ]
    
    feedbacks_data = [
        ("useful", None, None),  # useful
        ("not_useful", "incorrect", "Mauvaise info"),  # not_useful incorrect
        ("not_useful", "incomplete", "Incomplet"),  # not_useful incomplete
        ("not_useful", "irrelevant", "Hors sujet"),  # not_useful irrelevant
    ]
    
    base_time = datetime.now(timezone.utc) - timedelta(days=5)
    
    for i, ((user_content, assistant_content), (rating, reason, comment)) in enumerate(zip(messages_data, feedbacks_data)):
        m1 = Message(conversation_id=conv.id, role="user", content=user_content)
        m2 = Message(conversation_id=conv.id, role="assistant", content=assistant_content)
        db.add_all([m1, m2])
        db.flush()
        
        fb = MessageFeedback(
            message_id=m2.id,
            user_id=owner.id,
            rating=rating,
            reason_code=reason,
            comment=comment,
        )
        if with_dates:
            # Set created_at to different days for trend testing
            fb.created_at = base_time + timedelta(days=i)
        db.add(fb)
    
    db.commit()
    db.refresh(conv)


def _build_app(db_session, user: User):
    app = FastAPI()
    app.include_router(feedback_analytics_router)

    def _db_override():
        yield db_session

    app.dependency_overrides[get_db] = _db_override
    app.dependency_overrides[get_current_user] = lambda: user
    return app


def test_feedback_analytics_summary_requires_admin_or_responsable(sqlite_sessions):
    with sqlite_sessions() as db:
        candidate = _build_user("cand@example.com", "Cand", role="candidate")
        db.add(candidate)
        db.commit()
        db.refresh(candidate)
        app = _build_app(db, candidate)
        client = TestClient(app)
        resp = client.get("/api/admin/feedback-analytics/summary")
        assert resp.status_code == 403


def test_feedback_analytics_trend_requires_admin_or_responsable(sqlite_sessions):
    with sqlite_sessions() as db:
        candidate = _build_user("cand@example.com", "Cand", role="candidate")
        db.add(candidate)
        db.commit()
        db.refresh(candidate)
        app = _build_app(db, candidate)
        client = TestClient(app)
        resp = client.get("/api/admin/feedback-analytics/trend")
        assert resp.status_code == 403


def test_feedback_analytics_reasons_requires_admin_or_responsable(sqlite_sessions):
    with sqlite_sessions() as db:
        candidate = _build_user("cand@example.com", "Cand", role="candidate")
        db.add(candidate)
        db.commit()
        db.refresh(candidate)
        app = _build_app(db, candidate)
        client = TestClient(app)
        resp = client.get("/api/admin/feedback-analytics/reasons")
        assert resp.status_code == 403


def test_feedback_analytics_requires_authentication(sqlite_sessions):
    with sqlite_sessions() as db:
        app = FastAPI()
        app.include_router(feedback_analytics_router)
        def _db_override():
            yield db
        app.dependency_overrides[get_db] = _db_override
        client = TestClient(app)
        resp = client.get("/api/admin/feedback-analytics/summary")
        assert resp.status_code in {401, 403}


def test_feedback_analytics_summary_returns_correct_data(sqlite_sessions):
    with sqlite_sessions() as db:
        admin = _build_user("admin@example.com", "Admin", role="admin")
        db.add(admin)
        db.commit()
        db.refresh(admin)
        _seed_feedback_data(db, admin)
        app = _build_app(db, admin)
        client = TestClient(app)
        resp = client.get("/api/admin/feedback-analytics/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 4
        assert data["useful"] == 1
        assert data["not_useful"] == 3
        assert data["reasons"]["incorrect"] == 1
        assert data["reasons"]["incomplete"] == 1
        assert data["reasons"]["irrelevant"] == 1


def test_feedback_analytics_trend_returns_correct_data(sqlite_sessions):
    with sqlite_sessions() as db:
        admin = _build_user("admin@example.com", "Admin", role="admin")
        db.add(admin)
        db.commit()
        db.refresh(admin)
        _seed_feedback_data(db, admin, with_dates=True)
        app = _build_app(db, admin)
        client = TestClient(app)
        resp = client.get("/api/admin/feedback-analytics/trend")
        assert resp.status_code == 200
        data = resp.json()
        trend = data["trend"]
        # Should have 4 entries (one per day)
        assert len(trend) == 4
        # Each day should have 1 total feedback
        for point in trend:
            assert point["total"] == 1
            # Either useful or not_useful = 1
            assert point["useful"] + point["not_useful"] == 1


def test_feedback_analytics_reasons_returns_correct_data(sqlite_sessions):
    with sqlite_sessions() as db:
        admin = _build_user("admin@example.com", "Admin", role="admin")
        db.add(admin)
        db.commit()
        db.refresh(admin)
        _seed_feedback_data(db, admin)
        app = _build_app(db, admin)
        client = TestClient(app)
        resp = client.get("/api/admin/feedback-analytics/reasons")
        assert resp.status_code == 200
        data = resp.json()
        assert data["reasons"]["incorrect"] == 1
        assert data["reasons"]["incomplete"] == 1
        assert data["reasons"]["irrelevant"] == 1


def test_feedback_analytics_summary_excludes_useful_feedback_reasons(sqlite_sessions):
    """Les feedbacks useful ne doivent pas compter dans les motifs négatifs.

    La règle métier (et la contrainte DB ck_message_feedbacks_rating_fields)
    force reason_code=NULL pour les useful. Ce test vérifie néanmoins que le
    filtre SQL exclut bien tout useful du comptage des motifs, même si un
    useful existe dans les données : seul le not_useful avec reason_code est
    comptabilisé.
    """
    with sqlite_sessions() as db:
        admin = _build_user("admin@example.com", "Admin", role="admin")
        db.add(admin)
        db.commit()
        db.refresh(admin)

        session = GuestSession(
            id=uuid.uuid4(),
            guest_token_hash="hash",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            status="claimed",
            claimed_by=admin.id,
            claimed_at=datetime.now(timezone.utc),
        )
        db.add(session)
        db.flush()
        conv = Conversation(
            id=uuid.uuid4(),
            guest_session_id=session.id,
            candidate_id=admin.id,
            title="Conv",
        )
        db.add(conv)
        db.flush()
        # Deux messages assistants distincts (une contrainte UNIQUE lie message_id + user_id)
        m_neg = Message(conversation_id=conv.id, role="assistant", content="R négatif")
        m_pos = Message(conversation_id=conv.id, role="assistant", content="R positif")
        db.add_all([m_neg, m_pos])
        db.flush()

        # Feedback not_useful avec motif incorrect → doit compter (incorrect=1)
        fb_neg = MessageFeedback(
            message_id=m_neg.id,
            user_id=admin.id,
            rating="not_useful",
            reason_code="incorrect",
            comment="Mauvaise info",
        )
        # Feedback useful (reason_code NULL, conformément à la règle métier)
        # → ne doit PAS compter dans les motifs
        fb_pos = MessageFeedback(
            message_id=m_pos.id,
            user_id=admin.id,
            rating="useful",
            reason_code=None,
            comment=None,
        )
        db.add_all([fb_neg, fb_pos])
        db.commit()

        app = _build_app(db, admin)
        client = TestClient(app)

        resp = client.get("/api/admin/feedback-analytics/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert data["useful"] == 1
        assert data["not_useful"] == 1
        # Seul le not_useful incorrect compte : le useful est exclu des motifs
        assert data["reasons"]["incorrect"] == 1
        assert data["reasons"]["incomplete"] == 0
        assert data["reasons"]["irrelevant"] == 0

        resp = client.get("/api/admin/feedback-analytics/reasons")
        assert resp.status_code == 200
        data = resp.json()
        assert data["reasons"]["incorrect"] == 1
        assert data["reasons"]["incomplete"] == 0
        assert data["reasons"]["irrelevant"] == 0


def test_feedback_analytics_empty_database(sqlite_sessions):
    with sqlite_sessions() as db:
        admin = _build_user("admin@example.com", "Admin", role="admin")
        db.add(admin)
        db.commit()
        db.refresh(admin)
        app = _build_app(db, admin)
        client = TestClient(app)
        resp = client.get("/api/admin/feedback-analytics/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 0
        assert data["useful"] == 0
        assert data["not_useful"] == 0
        assert data["reasons"]["incorrect"] == 0
        assert data["reasons"]["incomplete"] == 0
        assert data["reasons"]["irrelevant"] == 0

        resp = client.get("/api/admin/feedback-analytics/trend")
        assert resp.status_code == 200
        data = resp.json()
        assert data["trend"] == []

        resp = client.get("/api/admin/feedback-analytics/reasons")
        assert resp.status_code == 200
        data = resp.json()
        assert data["reasons"]["incorrect"] == 0
        assert data["reasons"]["incomplete"] == 0
        assert data["reasons"]["irrelevant"] == 0
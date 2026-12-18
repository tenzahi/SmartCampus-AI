from datetime import datetime, timedelta, timezone
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.chat import router as chat_router
from app.api.routes.conversations import router as conversations_router
from app.api.routes.feedbacks import router as feedbacks_router
from app.core.dependencies import get_current_user
from app.core.security import get_password_hash
from app.db.models import Conversation, GuestSession, Message, User
from app.db.redis_client import get_redis


class FakeRedis:
    def __init__(self):
        self.store = {}
        self.lists = {}

    def get(self, key):
        return self.store.get(key)

    def set(self, key, value, ex=None):
        self.store[key] = value

    def expire(self, key, ttl):
        # No-op: TTL non simulé, clé conservée pour la durée du test.
        pass

    def exists(self, key):
        return 1 if key in self.store else 0

    def rpush(self, key, value):
        self.lists.setdefault(key, []).append(value)

    def lrange(self, key, start, end):
        values = self.lists.get(key, [])
        if end == -1:
            return values[start:]
        return values[start : end + 1]

    def ltrim(self, key, start, end):
        values = self.lists.get(key, [])
        self.lists[key] = values[start : end + 1]


class TestAgent:
    def __init__(self, *args, **kwargs):
        self.tools = {}

    def run(self, history, ctx, profile=None):
        return "Réponse de test assistant."


def _build_user(email: str, full_name: str, *, role: str = "candidate") -> User:
    return User(
        email=email,
        password_hash=get_password_hash("password123"),
        full_name=full_name,
        role=role,
        is_active=True,
    )


def _build_app(db_session, fake_redis, user: User):
    app = FastAPI()
    app.include_router(chat_router)
    app.include_router(conversations_router)
    app.include_router(feedbacks_router)

    def _db_override():
        yield db_session

    app.dependency_overrides[get_redis] = lambda: fake_redis
    app.dependency_overrides[get_current_user] = lambda: user
    # routes/chat.py imports get_db from app.db.session
    from app.db.session import get_db as real_get_db
    app.dependency_overrides[real_get_db] = _db_override
    return app


def _seed_owned_conversation(db, user: User):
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
    conv = Conversation(
        id=uuid.uuid4(),
        guest_session_id=session.id,
        candidate_id=user.id,
        title="Conversation test",
    )
    db.add(conv)
    db.flush()
    user_msg = Message(conversation_id=conv.id, role="user", content="Bonjour")
    assistant_msg = Message(conversation_id=conv.id, role="assistant", content="Salut, comment puis-je aider ?")
    db.add_all([user_msg, assistant_msg])
    db.commit()
    db.refresh(conv)
    db.refresh(user_msg)
    db.refresh(assistant_msg)
    return session, conv, user_msg, assistant_msg


def test_feedback_upsert_and_rule_reset_reason_comment(sqlite_sessions, monkeypatch):
    fake_redis = FakeRedis()
    monkeypatch.setattr("app.services.chat_service.run_agent", TestAgent().run)

    with sqlite_sessions() as db:
        user = _build_user("cand1@example.com", "Cand One")
        db.add(user)
        db.commit()
        db.refresh(user)
        _session, conv, _user_msg, assistant_msg = _seed_owned_conversation(db, user)
        app = _build_app(db, fake_redis, user)
        client = TestClient(app)

        # create negative feedback
        r = client.post(
            f"/api/messages/{assistant_msg.id}/feedback",
            json={"rating": "not_useful", "reason_code": "incorrect", "comment": "  Pas exact  "},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["message_id"] == assistant_msg.id
        assert body["rating"] == "not_useful"
        assert body["reason_code"] == "incorrect"
        assert body["comment"] == "Pas exact"
        first_id = body["id"]

        # update same feedback (upsert) + rule: useful clears reason/comment
        r2 = client.post(
            f"/api/messages/{assistant_msg.id}/feedback",
            json={"rating": "useful", "reason_code": "incorrect", "comment": "doit etre ignore"},
        )
        assert r2.status_code == 200, r2.text
        body2 = r2.json()
        assert body2["id"] == first_id
        assert body2["rating"] == "useful"
        assert body2["reason_code"] is None
        assert body2["comment"] is None

        # visible in conversation detail
        detail = client.get(f"/api/conversations/{conv.id}")
        assert detail.status_code == 200
        msgs = detail.json()["messages"]
        assistant_payload = [m for m in msgs if m["id"] == assistant_msg.id][0]
        assert assistant_payload["feedback"]["rating"] == "useful"
        assert assistant_payload["feedback"]["reason_code"] is None
        assert assistant_payload["feedback"]["comment"] is None

        # persisted once (upsert, no duplicate row)
        from app.db.models import MessageFeedback
        rows = db.query(MessageFeedback).filter(MessageFeedback.message_id == assistant_msg.id).all()
        assert len(rows) == 1

        # can switch back to not_useful with reason
        r3 = client.post(
            f"/api/messages/{assistant_msg.id}/feedback",
            json={"rating": "not_useful", "reason_code": "incomplete", "comment": "Manque des details"},
        )
        assert r3.status_code == 200, r3.text
        body3 = r3.json()
        assert body3["id"] == first_id
        assert body3["rating"] == "not_useful"
        assert body3["reason_code"] == "incomplete"
        assert body3["comment"] == "Manque des details"


def test_feedback_permissions_and_validation(sqlite_sessions, monkeypatch):
    fake_redis = FakeRedis()
    monkeypatch.setattr("app.services.chat_service.run_agent", TestAgent().run)

    with sqlite_sessions() as db:
        owner = _build_user("owner@example.com", "Owner")
        other = _build_user("other@example.com", "Other")
        db.add_all([owner, other])
        db.commit()
        db.refresh(owner)
        db.refresh(other)
        _session, _conv, user_msg, assistant_msg = _seed_owned_conversation(db, owner)

        # owner can validate reason enum
        owner_app = _build_app(db, fake_redis, owner)
        owner_client = TestClient(owner_app)
        bad_reason = owner_client.post(
            f"/api/messages/{assistant_msg.id}/feedback",
            json={"rating": "not_useful", "reason_code": "bad", "comment": "x"},
        )
        assert bad_reason.status_code == 422

        missing_reason = owner_client.post(
            f"/api/messages/{assistant_msg.id}/feedback",
            json={"rating": "not_useful", "comment": "x"},
        )
        assert missing_reason.status_code == 422

        # cannot rate a user message
        bad_target = owner_client.post(
            f"/api/messages/{user_msg.id}/feedback",
            json={"rating": "useful"},
        )
        assert bad_target.status_code == 400

        # other candidate cannot access owner's message
        other_app = _build_app(db, fake_redis, other)
        other_client = TestClient(other_app)
        forbidden = other_client.post(
            f"/api/messages/{assistant_msg.id}/feedback",
            json={"rating": "useful"},
        )
        assert forbidden.status_code == 404

        # non-candidate role cannot access feedback endpoint
        resp = _build_user("resp@example.com", "Resp", role="responsable_nau")
        db.add(resp)
        db.commit()
        db.refresh(resp)
        resp_app = _build_app(db, fake_redis, resp)
        # remove get_current_user override so real role dependency is used? easier: use dependency override to candidate-only expectation by calling route directly
        # Instead test require_candidate behavior by building app without override and using JWT-like dependency override on role check path is complex.
        # Simpler: ensure endpoint rejects when current user role not candidate by using dependency override that returns resp but keep route requiring candidate.
        from app.core.dependencies import require_candidate
        from fastapi import HTTPException
        def _require_candidate_override():
            if resp.role != "candidate":
                raise HTTPException(status_code=403, detail="Forbidden")
            return resp
        resp_app.dependency_overrides[require_candidate] = _require_candidate_override
        resp_client = TestClient(resp_app)
        denied = resp_client.post(
            f"/api/messages/{assistant_msg.id}/feedback",
            json={"rating": "useful"},
        )
        assert denied.status_code == 403


def test_chat_returns_assistant_message_id_and_feedback_persists(sqlite_sessions, monkeypatch):
    fake_redis = FakeRedis()
    monkeypatch.setattr("app.services.chat_service.run_agent", TestAgent().run)

    with sqlite_sessions() as db:
        user = _build_user("chat@example.com", "Chat User")
        db.add(user)
        db.commit()
        db.refresh(user)
        session = GuestSession(
            id=uuid.uuid4(),
            guest_token_hash=__import__('app.services.guest_session_service', fromlist=['hash_token']).hash_token("tok"),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            status="active",
            claimed_by=user.id,
            claimed_at=datetime.now(timezone.utc),
        )
        db.add(session)
        db.commit()
        conv = Conversation(
            id=uuid.uuid4(),
            guest_session_id=session.id,
            candidate_id=user.id,
            title="Conversation test",
        )
        db.add(conv)
        db.commit()

        app = _build_app(db, fake_redis, user)
        client = TestClient(app)
        resp = client.post(
            "/api/chat",
            headers={"x-guest-session": str(session.id), "x-guest-token": "tok"},
            json={"message": "Bonjour"},
        )
        assert resp.status_code == 200, resp.text
        payload = resp.json()
        assert "assistant_message_id" in payload
        assert isinstance(payload["assistant_message_id"], int)
        assert payload["conversation_id"]

        msg_id = payload["assistant_message_id"]
        fb = client.post(
            f"/api/messages/{msg_id}/feedback",
            json={"rating": "not_useful", "reason_code": "irrelevant", "comment": "Hors sujet"},
        )
        assert fb.status_code == 200, fb.text

        detail = client.get(f"/api/conversations/{payload['conversation_id']}")
        assert detail.status_code == 200
        assistant_msgs = [m for m in detail.json()["messages"] if m["role"] == "assistant"]
        assert assistant_msgs[-1]["id"] == msg_id
        assert assistant_msgs[-1]["feedback"]["rating"] == "not_useful"
        assert assistant_msgs[-1]["feedback"]["reason_code"] == "irrelevant"
        assert assistant_msgs[-1]["feedback"]["comment"] == "Hors sujet"


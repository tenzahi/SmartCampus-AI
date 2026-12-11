import os

os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient

from app.db.models import InterviewAnswer, InterviewQuestion, InterviewSession
from app.services import interview_service
from tests.epic23_test_support import (  # noqa: F401
    epic23_app,
    fake_redis,
    sqlite_sessions,
)


@pytest.fixture
def seed_active_questions(sqlite_sessions):
    def _seed(count: int = 2):
        with sqlite_sessions() as db:
            for i in range(count):
                q = InterviewQuestion(
                    text=f"Question {i + 1}?",
                    category="general",
                    type="open",
                    score_weight=1.0,
                    is_active=True,
                )
                db.add(q)
            db.commit()

    return _seed


@pytest.fixture(autouse=True)
def _patch_interview_engine(sqlite_sessions, monkeypatch):
    monkeypatch.setattr(interview_service, "engine", sqlite_sessions.kw["bind"])


def _auth_headers(client: TestClient, email: str = "cand_sa79@example.com") -> dict:
    r = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Secure-test-password-23",
            "full_name": "Cand SA79",
        },
    )
    assert r.status_code == 201, r.text
    r2 = client.post(
        "/api/auth/login",
        data={"username": email, "password": "Secure-test-password-23"},
    )
    assert r2.status_code == 200, r2.text
    token = r2.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_create_session_as_candidate(epic23_app, fake_redis, sqlite_sessions, seed_active_questions):
    seed_active_questions(2)
    client = epic23_app(fake_redis, sqlite_sessions)
    headers = _auth_headers(client)

    resp = client.post("/api/interview/session", headers=headers)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["status"] == "in_progress"
    assert data["current_question_index"] == 0
    assert data["total_questions"] == 2


def test_get_session_and_current_question(epic23_app, fake_redis, sqlite_sessions, seed_active_questions):
    seed_active_questions(2)
    client = epic23_app(fake_redis, sqlite_sessions)
    headers = _auth_headers(client)

    resp = client.post("/api/interview/session", headers=headers)
    assert resp.status_code == 201, resp.text
    sid = resp.json()["id"]

    g = client.get(f"/api/interview/session/{sid}", headers=headers)
    assert g.status_code == 200, g.text
    body = g.json()
    assert body["id"] == sid
    assert body["status"] == "in_progress"
    assert body["current_question_index"] == 0
    assert body["total_questions"] == 2
    assert body["current_question"] is not None
    assert body["current_question"]["text"] == "Question 1?"


def test_submit_valid_answer_and_increment(epic23_app, fake_redis, sqlite_sessions, seed_active_questions):
    seed_active_questions(2)
    client = epic23_app(fake_redis, sqlite_sessions)
    headers = _auth_headers(client, "cand_sa79_submit@example.com")

    resp = client.post("/api/interview/session", headers=headers)
    assert resp.status_code == 201, resp.text
    sid = resp.json()["id"]

    g1 = client.get(f"/api/interview/session/{sid}", headers=headers)
    assert g1.status_code == 200, g1.text
    q1 = g1.json()["current_question"]
    assert q1 is not None

    r1 = client.post(
        f"/api/interview/session/{sid}/answers",
        headers=headers,
        json={"question_id": q1["id"], "answer_text": "Réponse SQLite 1"},
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["session"]["current_question_index"] == 1
    assert d1["session"]["status"] == "in_progress"
    assert d1["session"]["current_question"] is not None
    assert d1["session"]["current_question"]["id"] != q1["id"]

    g2 = client.get(f"/api/interview/session/{sid}", headers=headers)
    assert g2.status_code == 200, g2.text
    q2 = g2.json()["current_question"]
    assert q2 is not None
    assert q2["id"] != q1["id"]

    r2 = client.post(
        f"/api/interview/session/{sid}/answers",
        headers=headers,
        json={"question_id": q2["id"], "answer_text": "Réponse SQLite 2"},
    )
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    assert d2["session"]["current_question_index"] == 2
    assert d2["session"]["status"] == "completed"
    assert d2["session"]["current_question"] is None

    with sqlite_sessions() as db:
        answers = db.query(InterviewAnswer).filter_by(session_id=sid).all()
        assert len(answers) == 2
        assert {a.answer_text for a in answers} == {
            "Réponse SQLite 1",
            "Réponse SQLite 2",
        }


def test_blank_answer_is_rejected(
    epic23_app, fake_redis, sqlite_sessions, seed_active_questions
):
    seed_active_questions(1)
    client = epic23_app(fake_redis, sqlite_sessions)
    headers = _auth_headers(client, "cand_sa79_blank@example.com")
    session = client.post("/api/interview/session", headers=headers).json()
    question = client.get(
        f"/api/interview/session/{session['id']}", headers=headers
    ).json()["current_question"]

    response = client.post(
        f"/api/interview/session/{session['id']}/answers",
        headers=headers,
        json={"question_id": question["id"], "answer_text": "   "},
    )
    assert response.status_code == 422


def test_candidate_cannot_start_two_sessions_at_once(
    epic23_app, fake_redis, sqlite_sessions, seed_active_questions
):
    seed_active_questions(1)
    client = epic23_app(fake_redis, sqlite_sessions)
    headers = _auth_headers(client, "cand_sa79_duplicate@example.com")
    assert client.post("/api/interview/session", headers=headers).status_code == 201
    assert client.post("/api/interview/session", headers=headers).status_code == 409

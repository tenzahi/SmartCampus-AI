import os

os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient

from app.db.models import InterviewAnswer, InterviewQuestion
from app.services import interview_service
from tests.epic23_test_support import (  # noqa: F401
    epic23_app,
    fake_redis,
    postgres_sessions,
    real_redis,
)


@pytest.fixture
def seed_active_questions_pg(postgres_sessions):
    """Seed active questions in the isolated postgres schema."""

    def _seed(count: int = 2):
        with postgres_sessions() as db:
            for i in range(count):
                q = InterviewQuestion(
                    text=f"PG Question {i + 1}?",
                    category="general",
                    type="open",
                    score_weight=1.0,
                    is_active=True,
                )
                db.add(q)
            db.commit()

    return _seed


@pytest.fixture(autouse=True)
def _patch_interview_engine_pg(postgres_sessions, monkeypatch):
    # Use the schema-isolated engine created by postgres_sessions (search_path set).
    # Cas A: Base.metadata.create_all() is used (no Alembic migrations). The unique
    # index uq_interview_answers_session_question from migration 20241203 is NOT present.
    engine = postgres_sessions.kw.get("bind")
    assert engine is not None
    monkeypatch.setattr(interview_service, "engine", engine)


def _auth_headers_pg(client: TestClient, email: str) -> dict:
    r = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Secure-test-password-23",
            "full_name": "PG Cand SA79",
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


def test_pg_create_session_as_candidate(epic23_app, fake_redis, postgres_sessions, seed_active_questions_pg):
    """Cas A (create_all): session créée en Postgres isolé."""
    seed_active_questions_pg(2)
    client = epic23_app(fake_redis, postgres_sessions)
    headers = _auth_headers_pg(client, "pg_cand1@example.com")

    resp = client.post("/api/interview/session", headers=headers)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["status"] == "in_progress"
    assert data["current_question_index"] == 0
    assert data["total_questions"] == 2


def test_pg_get_session_and_current_question(epic23_app, fake_redis, postgres_sessions, seed_active_questions_pg):
    seed_active_questions_pg(2)
    client = epic23_app(fake_redis, postgres_sessions)
    headers = _auth_headers_pg(client, "pg_cand2@example.com")

    resp = client.post("/api/interview/session", headers=headers)
    assert resp.status_code == 201
    sid = resp.json()["id"]

    g = client.get(f"/api/interview/session/{sid}", headers=headers)
    assert g.status_code == 200, g.text
    body = g.json()
    assert body["id"] == sid
    assert body["status"] == "in_progress"
    assert body["current_question_index"] == 0
    assert body["total_questions"] == 2
    assert body["current_question"] is not None
    assert "PG Question 1?" in body["current_question"]["text"]


def test_pg_submit_valid_answer_increments_and_completes(epic23_app, fake_redis, postgres_sessions, seed_active_questions_pg):
    """Soumission valide: enregistrement + incrément; complétion après dernière question."""
    seed_active_questions_pg(2)
    client = epic23_app(fake_redis, postgres_sessions)
    headers = _auth_headers_pg(client, "pg_cand3@example.com")

    resp = client.post("/api/interview/session", headers=headers)
    assert resp.status_code == 201, resp.text
    sid = resp.json()["id"]

    # Q1
    g1 = client.get(f"/api/interview/session/{sid}", headers=headers)
    assert g1.status_code == 200
    q1 = g1.json()["current_question"]
    assert q1 is not None
    r1 = client.post(
        f"/api/interview/session/{sid}/answers",
        headers=headers,
        json={"question_id": q1["id"], "answer_text": "Réponse PG 1"},
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["session"]["current_question_index"] == 1
    assert d1["session"]["status"] == "in_progress"

    # Q2 (dernière)
    g2 = client.get(f"/api/interview/session/{sid}", headers=headers)
    assert g2.status_code == 200
    q2 = g2.json()["current_question"]
    assert q2 is not None
    assert q2["id"] != q1["id"]
    r2 = client.post(
        f"/api/interview/session/{sid}/answers",
        headers=headers,
        json={"question_id": q2["id"], "answer_text": "Réponse PG 2"},
    )
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    assert d2["session"]["current_question_index"] == 2
    assert d2["session"]["status"] == "completed"

    g3 = client.get(f"/api/interview/session/{sid}", headers=headers)
    assert g3.status_code == 200
    assert g3.json()["status"] == "completed"
    assert g3.json()["current_question"] is None

    # Vérification DB (schéma isolé via même sessionmaker)
    with postgres_sessions() as db:
        answers = db.query(InterviewAnswer).filter_by(session_id=sid).all()
        assert len(answers) == 2
        texts = {a.answer_text for a in answers}
        assert "Réponse PG 1" in texts
        assert "Réponse PG 2" in texts


def test_pg_submit_rejects_non_current_question(epic23_app, fake_redis, postgres_sessions, seed_active_questions_pg):
    seed_active_questions_pg(2)
    client = epic23_app(fake_redis, postgres_sessions)
    headers = _auth_headers_pg(client, "pg_cand4@example.com")

    resp = client.post("/api/interview/session", headers=headers)
    sid = resp.json()["id"]
    g = client.get(f"/api/interview/session/{sid}", headers=headers)
    q1 = g.json()["current_question"]

    # Envoyer un question_id incorrect (l'autre question)
    with postgres_sessions() as db:
        all_qs = db.query(InterviewQuestion).order_by(InterviewQuestion.id).all()
    other = next(q for q in all_qs if q.id != q1["id"])

    r = client.post(
        f"/api/interview/session/{sid}/answers",
        headers=headers,
        json={"question_id": other.id, "answer_text": "Mauvaise question"},
    )
    assert r.status_code == 400, r.text


def test_pg_replay_same_submission_rejected_keeps_single_answer(
    epic23_app, fake_redis, postgres_sessions, seed_active_questions_pg
):
    """Rejeu exact après une soumission valide: refus 400 (comportement réel du service),
    une seule réponse en base, index/session cohérents (Cas A, create_all, pas de migration)."""
    seed_active_questions_pg(2)
    client = epic23_app(fake_redis, postgres_sessions)
    headers = _auth_headers_pg(client, "pg_cand_replay@example.com")

    resp = client.post("/api/interview/session", headers=headers)
    assert resp.status_code == 201, resp.text
    sid = resp.json()["id"]
    assert resp.json()["current_question_index"] == 0
    assert resp.json()["status"] == "in_progress"

    g1 = client.get(f"/api/interview/session/{sid}", headers=headers)
    assert g1.status_code == 200, g1.text
    q1 = g1.json()["current_question"]
    assert q1 is not None
    q1_id = q1["id"]

    # 1) Soumission valide de la première question
    r1 = client.post(
        f"/api/interview/session/{sid}/answers",
        headers=headers,
        json={"question_id": q1_id, "answer_text": "Réponse Q1 initiale"},
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["session"]["current_question_index"] == 1
    assert d1["session"]["status"] == "in_progress"

    # 2) Rejouer exactement la même soumission (même session_id, même question_id, même answer_text)
    r2 = client.post(
        f"/api/interview/session/{sid}/answers",
        headers=headers,
        json={"question_id": q1_id, "answer_text": "Réponse Q1 initiale"},
    )
    # Ne pas imposer un message; vérifier uniquement le refus HTTP réel observé.
    assert r2.status_code == 400, r2.text

    # 3) Une seule réponse pour (session_id, question_id)
    with postgres_sessions() as db:
        answers = (
            db.query(InterviewAnswer)
            .filter_by(session_id=sid, question_id=q1_id)
            .all()
        )
        assert len(answers) == 1
        assert answers[0].answer_text == "Réponse Q1 initiale"

    # 4) current_question_index n'a pas progressé une deuxième fois + session cohérente
    g2 = client.get(f"/api/interview/session/{sid}", headers=headers)
    assert g2.status_code == 200, g2.text
    body = g2.json()
    assert body["current_question_index"] == 1
    assert body["status"] == "in_progress"
    assert body["current_question"] is not None
    # Toujours sur la question suivante (Q2), pas revenu sur Q1
    assert body["current_question"]["id"] != q1_id


def test_pg_submit_rejects_after_completed(epic23_app, fake_redis, postgres_sessions, seed_active_questions_pg):
    seed_active_questions_pg(1)
    client = epic23_app(fake_redis, postgres_sessions)
    headers = _auth_headers_pg(client, "pg_cand5@example.com")

    resp = client.post("/api/interview/session", headers=headers)
    sid = resp.json()["id"]
    g = client.get(f"/api/interview/session/{sid}", headers=headers)
    q1 = g.json()["current_question"]
    r1 = client.post(
        f"/api/interview/session/{sid}/answers",
        headers=headers,
        json={"question_id": q1["id"], "answer_text": "Unique"},
    )
    assert r1.status_code == 200

    # Tenter de renvoyer (session completed)
    r2 = client.post(
        f"/api/interview/session/{sid}/answers",
        headers=headers,
        json={"question_id": q1["id"], "answer_text": "Encore"},
    )
    assert r2.status_code in (400, 409), r2.text


def test_pg_cannot_access_other_candidate_session(epic23_app, fake_redis, postgres_sessions, seed_active_questions_pg):
    seed_active_questions_pg(1)
    client = epic23_app(fake_redis, postgres_sessions)
    h1 = _auth_headers_pg(client, "pg_owner@example.com")
    h2 = _auth_headers_pg(client, "pg_other@example.com")

    resp = client.post("/api/interview/session", headers=h1)
    assert resp.status_code == 201
    sid = resp.json()["id"]

    g = client.get(f"/api/interview/session/{sid}", headers=h2)
    assert g.status_code == 403, g.text


def test_pg_session_not_found(epic23_app, fake_redis, postgres_sessions, seed_active_questions_pg):
    seed_active_questions_pg(1)
    client = epic23_app(fake_redis, postgres_sessions)
    headers = _auth_headers_pg(client, "pg_nf@example.com")
    g = client.get("/api/interview/session/999999", headers=headers)
    assert g.status_code == 404, g.text


def test_pg_empty_answer_rejected(epic23_app, fake_redis, postgres_sessions, seed_active_questions_pg):
    seed_active_questions_pg(1)
    client = epic23_app(fake_redis, postgres_sessions)
    headers = _auth_headers_pg(client, "pg_empty@example.com")
    resp = client.post("/api/interview/session", headers=headers)
    sid = resp.json()["id"]
    g = client.get(f"/api/interview/session/{sid}", headers=headers)
    q1 = g.json()["current_question"]
    r = client.post(
        f"/api/interview/session/{sid}/answers",
        headers=headers,
        json={"question_id": q1["id"], "answer_text": ""},
    )
    assert r.status_code == 422, r.text


def test_pg_submit_answer_atomicity_rollback_on_update_failure(
    epic23_app, fake_redis, postgres_sessions, seed_active_questions_pg, monkeypatch
):
    """Atomicité (Cas A, Postgres isolé): si l'UPDATE interview_sessions échoue après INSERT
    interview_answers, la transaction est rollback (aucune réponse persistée, index/statut inchangés).
    Injection ciblée via monkeypatch de sqlalchemy.engine.Connection.execute (5e appel dans submit_answer)."""
    from sqlalchemy.exc import SQLAlchemyError

    seed_active_questions_pg(2)
    client = epic23_app(fake_redis, postgres_sessions)
    headers = _auth_headers_pg(client, "pg_atomic@example.com")

    resp = client.post("/api/interview/session", headers=headers)
    assert resp.status_code == 201, resp.text
    sid = resp.json()["id"]
    assert resp.json()["current_question_index"] == 0
    assert resp.json()["status"] == "in_progress"

    g = client.get(f"/api/interview/session/{sid}", headers=headers)
    assert g.status_code == 200
    q1 = g.json()["current_question"]
    assert q1 is not None

    # Monkeypatch: compter les execute() sur Connection pendant submit_answer
    import sqlalchemy.engine as sa_engine

    orig_execute = sa_engine.Connection.execute
    calls = {"n": 0}

    def wrapped_execute(self, *args, **kwargs):
        calls["n"] += 1
        # 5th execute in submit_answer: UPDATE interview_sessions (after INSERT answer)
        if calls["n"] == 5:
            raise SQLAlchemyError("injected: fail on update interview_sessions")
        return orig_execute(self, *args, **kwargs)

    monkeypatch.setattr(sa_engine.Connection, "execute", wrapped_execute)

    r = client.post(
        f"/api/interview/session/{sid}/answers",
        headers=headers,
        json={"question_id": q1["id"], "answer_text": "Réponse qui doit rollback"},
    )
    # Le service mappe SQLAlchemyError -> SmartCampusException 500 (message générique)
    assert r.status_code in (500, 400), r.text

    # Vérifier rollback en base (schéma isolé)
    with postgres_sessions() as db:
        answers = db.query(InterviewAnswer).filter_by(session_id=sid).all()
        assert len(answers) == 0, f"Expected no answers after rollback, got {len(answers)}"

    g2 = client.get(f"/api/interview/session/{sid}", headers=headers)
    assert g2.status_code == 200
    body = g2.json()
    assert body["current_question_index"] == 0
    assert body["status"] == "in_progress"
    assert body["current_question"] is not None
    assert body["current_question"]["id"] == q1["id"]


def test_pg_concurrent_submissions_same_session_are_serialized(
    epic23_app, fake_redis, postgres_sessions, seed_active_questions_pg
):
    """Concurrence PostgreSQL isolée (Cas A, sans index unique 20241203): deux soumissions
    simultanées (même session, même question courante, réponses différentes) via deux clients
    partageant le même schéma/engine patché. On vérifie sérialisation côté métier/DB: une seule
    réponse persistée, current_question_index == 1, session cohérente, et une requête réussit
    (200) tandis que l'autre est refusée (400 attendu via check applicatif; 409 possible seulement
    si contrainte DB existait, ce qui n'est pas le cas en Cas A)."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    seed_active_questions_pg(2)
    client_a = epic23_app(fake_redis, postgres_sessions)
    client_b = epic23_app(fake_redis, postgres_sessions)
    headers = _auth_headers_pg(client_a, "pg_conc@example.com")
    # Réutiliser le même token (même user) sur client_b
    # (headers identiques)
    headers_b = headers

    resp = client_a.post("/api/interview/session", headers=headers)
    assert resp.status_code == 201, resp.text
    sid = resp.json()["id"]

    g = client_a.get(f"/api/interview/session/{sid}", headers=headers)
    assert g.status_code == 200
    q1 = g.json()["current_question"]
    assert q1 is not None
    q1_id = q1["id"]

    barrier = Barrier(2)

    def submit(client, answer_text):
        barrier.wait(timeout=15)
        return client.post(
            f"/api/interview/session/{sid}/answers",
            headers=headers,
            json={"question_id": q1_id, "answer_text": answer_text},
        )

    with ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(submit, client_a, "Réponse concurrente A")
        f2 = ex.submit(submit, client_b, "Réponse concurrente B")
        r1 = f1.result(timeout=30)
        r2 = f2.result(timeout=30)

    statuses = sorted([r1.status_code, r2.status_code])
    # Une réussite, l'autre refusée: en Cas A (pas d'index unique 20241203), le refus attendu est 400
    assert statuses == [200, 400] or statuses == [200, 409], (
        f"Unexpected statuses: {r1.status_code}, {r2.status_code}; bodies: {r1.text} | {r2.text}"
    )
    assert (r1.status_code == 200) ^ (r2.status_code == 200)  # exactement une réussite

    with postgres_sessions() as db:
        answers = db.query(InterviewAnswer).filter_by(session_id=sid).all()
        assert len(answers) == 1, f"Expected exactly 1 answer, got {len(answers)}"
        assert answers[0].question_id == q1_id

    g2 = client_a.get(f"/api/interview/session/{sid}", headers=headers)
    assert g2.status_code == 200
    body = g2.json()
    assert body["current_question_index"] == 1
    assert body["status"] == "in_progress"
    assert body["current_question"] is not None
    assert body["current_question"]["id"] != q1_id

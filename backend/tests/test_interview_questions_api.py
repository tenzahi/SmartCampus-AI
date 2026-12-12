import os

os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient

from app.services import evaluation_criteria_service, question_bank_service
from tests.epic23_test_support import (  # noqa: F401
    epic23_app,
    fake_redis,
    postgres_sessions,
    set_user_role,
)


@pytest.fixture(autouse=True)
def _patch_sa78_engines(postgres_sessions, monkeypatch):
    monkeypatch.setattr(question_bank_service, "engine", postgres_sessions.kw["bind"])
    monkeypatch.setattr(evaluation_criteria_service, "engine", postgres_sessions.kw["bind"])


def _register(client: TestClient, email: str) -> int:
    r = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Secure-test-password-23",
            "full_name": "SA78 Questions Test",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["user_id"]


def _login(client: TestClient, email: str) -> dict:
    r = client.post(
        "/api/auth/login",
        data={"username": email, "password": "Secure-test-password-23"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _make_writer(client: TestClient, postgres_sessions, email: str, role: str = "responsable_nau") -> dict:
    uid = _register(client, email)
    set_user_role(postgres_sessions, uid, role)
    return _login(client, email)


def _make_candidate(client: TestClient, email: str) -> dict:
    _register(client, email)
    return _login(client, email)


def test_questions_list_requires_auth(epic23_app, fake_redis, postgres_sessions):
    client = epic23_app(fake_redis, postgres_sessions)
    assert client.get("/api/interview/questions").status_code == 401


def test_questions_list_authorized_for_authenticated_roles(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    cand = _make_candidate(client, "qcand-read@example.com")
    cand_resp = client.get(
        "/api/interview/questions", headers=_auth_headers(cand["access_token"])
    )
    assert cand_resp.status_code == 200, cand_resp.text

    uid = _register(client, "qrn-read@example.com")
    set_user_role(postgres_sessions, uid, "responsable_nau")
    rn = _login(client, "qrn-read@example.com")
    rn_resp = client.get(
        "/api/interview/questions", headers=_auth_headers(rn["access_token"])
    )
    assert rn_resp.status_code == 200, rn_resp.text

    uid = _register(client, "qadm-read@example.com")
    set_user_role(postgres_sessions, uid, "admin")
    adm = _login(client, "qadm-read@example.com")
    adm_resp = client.get(
        "/api/interview/questions", headers=_auth_headers(adm["access_token"])
    )
    assert adm_resp.status_code == 200, adm_resp.text


def test_questions_create_valid_as_catalogue_writer(epic23_app, fake_redis, postgres_sessions):
    client = epic23_app(fake_redis, postgres_sessions)
    writer = _make_writer(client, postgres_sessions, "qwriter@example.com")
    resp = client.post(
        "/api/interview/questions",
        headers=_auth_headers(writer["access_token"]),
        json={
            "text": "Quelle est votre expérience ?",
            "category": "general",
            "type": "open",
            "score_weight": 1.5,
            "is_active": True,
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["text"] == "Quelle est votre expérience ?"
    assert body["category"] == "general"
    assert body["type"] == "open"
    assert body["score_weight"] == 1.5
    assert body["is_active"] is True
    assert body["id"]


def test_questions_create_refused_for_candidate_and_unauthenticated(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    payload = {"text": "Q?", "score_weight": 1.0}
    assert client.post("/api/interview/questions", json=payload).status_code == 401
    cand = _make_candidate(client, "qcand-write@example.com")
    assert client.post(
        "/api/interview/questions",
        headers=_auth_headers(cand["access_token"]),
        json=payload,
    ).status_code == 403


def test_questions_create_invalid_data(epic23_app, fake_redis, postgres_sessions):
    client = epic23_app(fake_redis, postgres_sessions)
    writer = _make_writer(client, postgres_sessions, "qwriter-inv@example.com", "admin")
    token = writer["access_token"]
    assert client.post(
        "/api/interview/questions",
        headers=_auth_headers(token),
        json={"category": "x"},
    ).status_code == 422
    assert client.post(
        "/api/interview/questions",
        headers=_auth_headers(token),
        json={"text": "Q?", "score_weight": 99},
    ).status_code == 422
    assert client.post(
        "/api/interview/questions",
        headers=_auth_headers(token),
        json={"text": "Q?", "score_weight": 0.0},
    ).status_code == 422


def test_questions_list_filters_and_get_by_id(epic23_app, fake_redis, postgres_sessions):
    client = epic23_app(fake_redis, postgres_sessions)
    writer = _make_writer(client, postgres_sessions, "qadmin@example.com", "admin")
    token_admin = writer["access_token"]
    r1 = client.post(
        "/api/interview/questions",
        headers=_auth_headers(token_admin),
        json={"text": "Tech question?", "category": "tech", "is_active": True},
    )
    assert r1.status_code == 201
    id1 = r1.json()["id"]
    r2 = client.post(
        "/api/interview/questions",
        headers=_auth_headers(token_admin),
        json={"text": "HR question?", "category": "hr", "is_active": False},
    )
    assert r2.status_code == 201
    cand = _make_candidate(client, "qcand@example.com")
    token_cand = cand["access_token"]
    resp = client.get("/api/interview/questions", headers=_auth_headers(token_cand))
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert any(q["id"] == id1 for q in items)
    assert all(q["is_active"] is True for q in items)
    resp2 = client.get(
        "/api/interview/questions?active=false&category=hr",
        headers=_auth_headers(token_cand),
    )
    assert resp2.status_code == 200
    items2 = resp2.json()
    assert items2 == []
    resp3 = client.get(
        "/api/interview/questions?active=false&q=HR",
        headers=_auth_headers(token_cand),
    )
    assert resp3.status_code == 200
    assert resp3.json() == []
    resp4 = client.get(f"/api/interview/questions/{id1}", headers=_auth_headers(token_cand))
    assert resp4.status_code == 200
    assert resp4.json()["id"] == id1
    staff_all = client.get(
        "/api/interview/questions?active=false",
        headers=_auth_headers(token_admin),
    )
    assert any(
        q["id"] == r2.json()["id"] and not q["is_active"]
        for q in staff_all.json()
    )


def test_questions_update_as_catalogue_writer_and_refused_for_candidate(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    writer = _make_writer(client, postgres_sessions, "qadmin2@example.com", "admin")
    token = writer["access_token"]
    r = client.post(
        "/api/interview/questions",
        headers=_auth_headers(token),
        json={"text": "To edit?", "score_weight": 1.0},
    )
    assert r.status_code == 201
    qid = r.json()["id"]
    r_up = client.put(
        f"/api/interview/questions/{qid}",
        headers=_auth_headers(token),
        json={"text": "Edited?", "score_weight": 2.0},
    )
    assert r_up.status_code == 200, r_up.text
    assert r_up.json()["text"] == "Edited?"
    assert r_up.json()["score_weight"] == 2.0
    assert client.put(
        f"/api/interview/questions/{qid}",
        headers=_auth_headers(token),
        json={"score_weight": 99},
    ).status_code == 422
    cand = _make_candidate(client, "qcand-edit@example.com")
    assert client.put(
        f"/api/interview/questions/{qid}",
        headers=_auth_headers(cand["access_token"]),
        json={"text": "Nope?"},
    ).status_code == 403
    assert client.put(
        f"/api/interview/questions/{qid}",
        headers=_auth_headers(token),
        json={"text": "   "},
    ).status_code == 400


def test_questions_toggle_active_as_catalogue_writer(epic23_app, fake_redis, postgres_sessions):
    client = epic23_app(fake_redis, postgres_sessions)
    writer = _make_writer(client, postgres_sessions, "qadmin-toggle@example.com", "admin")
    token = writer["access_token"]
    r = client.post(
        "/api/interview/questions",
        headers=_auth_headers(token),
        json={"text": "Toggle?", "is_active": True},
    )
    assert r.status_code == 201
    qid = r.json()["id"]
    r_tog = client.patch(
        f"/api/interview/questions/{qid}/toggle-active",
        headers=_auth_headers(token),
    )
    assert r_tog.status_code == 200, r_tog.text
    assert r_tog.json()["is_active"] is False
    r_tog2 = client.patch(
        f"/api/interview/questions/{qid}/toggle-active",
        headers=_auth_headers(token),
    )
    assert r_tog2.status_code == 200
    assert r_tog2.json()["is_active"] is True


def test_questions_soft_delete_admin_only(epic23_app, fake_redis, postgres_sessions):
    client = epic23_app(fake_redis, postgres_sessions)
    admin = _make_writer(client, postgres_sessions, "qadmin-del@example.com", "admin")
    token_admin = admin["access_token"]
    r = client.post(
        "/api/interview/questions",
        headers=_auth_headers(token_admin),
        json={"text": "To delete?", "is_active": True},
    )
    assert r.status_code == 201
    qid = r.json()["id"]
    rn = _make_writer(client, postgres_sessions, "qrn-del@example.com", "responsable_nau")
    assert client.delete(
        f"/api/interview/questions/{qid}",
        headers=_auth_headers(rn["access_token"]),
    ).status_code == 403
    r_del = client.delete(
        f"/api/interview/questions/{qid}",
        headers=_auth_headers(token_admin),
    )
    assert r_del.status_code == 200, r_del.text
    assert r_del.json()["is_active"] is False
    assert client.delete(
        "/api/interview/questions/999999",
        headers=_auth_headers(token_admin),
    ).status_code == 404
    # Un candidat ne doit pas voir les questions inactives/supprimées.
    cand = _make_candidate(client, "qcand-after-del@example.com")
    listed = client.get("/api/interview/questions?active=false", headers=_auth_headers(cand["access_token"]))
    assert listed.status_code == 200
    match = [q for q in listed.json() if q["id"] == qid]
    assert match == []

    # Un administrateur/responsable peut voir les questions inactives pour gestion.
    staff_listed = client.get(
        "/api/interview/questions?active=false",
        headers=_auth_headers(token_admin),
    )
    assert staff_listed.status_code == 200
    staff_match = [q for q in staff_listed.json() if q["id"] == qid]
    assert staff_match and staff_match[0]["is_active"] is False

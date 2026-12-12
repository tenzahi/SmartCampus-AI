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
            "full_name": "SA78 Criteria Test",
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


def test_criteria_list_requires_auth(epic23_app, fake_redis, postgres_sessions):
    client = epic23_app(fake_redis, postgres_sessions)
    assert client.get("/api/interview/criteria").status_code == 401


def test_criteria_list_authorized_for_authenticated_roles(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    cand = _make_candidate(client, "ccand-read@example.com")
    cand_resp = client.get(
        "/api/interview/criteria", headers=_auth_headers(cand["access_token"])
    )
    assert cand_resp.status_code == 200, cand_resp.text

    uid = _register(client, "crn-read@example.com")
    set_user_role(postgres_sessions, uid, "responsable_nau")
    rn = _login(client, "crn-read@example.com")
    rn_resp = client.get(
        "/api/interview/criteria", headers=_auth_headers(rn["access_token"])
    )
    assert rn_resp.status_code == 200, rn_resp.text

    uid = _register(client, "cadm-read@example.com")
    set_user_role(postgres_sessions, uid, "admin")
    adm = _login(client, "cadm-read@example.com")
    adm_resp = client.get(
        "/api/interview/criteria", headers=_auth_headers(adm["access_token"])
    )
    assert adm_resp.status_code == 200, adm_resp.text


def test_criteria_create_valid_as_catalogue_writer(epic23_app, fake_redis, postgres_sessions):
    client = epic23_app(fake_redis, postgres_sessions)
    writer = _make_writer(client, postgres_sessions, "cwriter@example.com")
    resp = client.post(
        "/api/interview/criteria",
        headers=_auth_headers(writer["access_token"]),
        json={
            "name": "Communication",
            "description": "Clarté d'expression",
            "max_score": 20.0,
            "is_active": True,
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["name"] == "Communication"
    assert body["description"] == "Clarté d'expression"
    assert body["max_score"] == 20.0
    assert body["is_active"] is True
    assert body["id"]


def test_criteria_create_refused_for_candidate_and_unauthenticated(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    payload = {"name": "X", "max_score": 10.0}
    assert client.post("/api/interview/criteria", json=payload).status_code == 401
    cand = _make_candidate(client, "ccand-write@example.com")
    assert client.post(
        "/api/interview/criteria",
        headers=_auth_headers(cand["access_token"]),
        json=payload,
    ).status_code == 403


def test_criteria_create_invalid_data(epic23_app, fake_redis, postgres_sessions):
    client = epic23_app(fake_redis, postgres_sessions)
    writer = _make_writer(client, postgres_sessions, "cwriter-inv@example.com", "admin")
    token = writer["access_token"]
    assert client.post(
        "/api/interview/criteria",
        headers=_auth_headers(token),
        json={"max_score": 10.0},
    ).status_code == 422
    assert client.post(
        "/api/interview/criteria",
        headers=_auth_headers(token),
        json={"name": "X"},
    ).status_code == 422
    assert client.post(
        "/api/interview/criteria",
        headers=_auth_headers(token),
        json={"name": "X", "max_score": 0.0},
    ).status_code == 422
    assert client.post(
        "/api/interview/criteria",
        headers=_auth_headers(token),
        json={"name": "X", "max_score": 101.0},
    ).status_code == 422


def test_criteria_list_search_and_get_by_id(epic23_app, fake_redis, postgres_sessions):
    client = epic23_app(fake_redis, postgres_sessions)
    writer = _make_writer(client, postgres_sessions, "cadmin@example.com", "admin")
    token_admin = writer["access_token"]
    r1 = client.post(
        "/api/interview/criteria",
        headers=_auth_headers(token_admin),
        json={"name": "Technique", "description": "Hard skills", "max_score": 10.0, "is_active": True},
    )
    assert r1.status_code == 201
    id1 = r1.json()["id"]
    r2 = client.post(
        "/api/interview/criteria",
        headers=_auth_headers(token_admin),
        json={"name": "Communication", "description": "Soft skills", "max_score": 10.0, "is_active": False},
    )
    assert r2.status_code == 201
    cand = _make_candidate(client, "ccand@example.com")
    token_cand = cand["access_token"]
    resp = client.get("/api/interview/criteria", headers=_auth_headers(token_cand))
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert any(c["id"] == id1 for c in items)
    assert all(c["is_active"] is True for c in items)
    # Un candidat ne voit pas les critères inactifs, même en demandant active=false.
    resp2 = client.get(
        "/api/interview/criteria?active=false&q=Comm",
        headers=_auth_headers(token_cand),
    )
    assert resp2.status_code == 200
    items2 = resp2.json()
    assert items2 == []

    # Le staff peut consulter les critères inactifs.
    staff_resp = client.get(
        "/api/interview/criteria?active=false&q=Comm",
        headers=_auth_headers(token_admin),
    )
    assert staff_resp.status_code == 200
    staff_items = staff_resp.json()
    assert any(c["id"] == r2.json()["id"] and c["is_active"] is False for c in staff_items)
    resp3 = client.get(f"/api/interview/criteria/{id1}", headers=_auth_headers(token_cand))
    assert resp3.status_code == 200
    assert resp3.json()["id"] == id1


def test_criteria_update_as_catalogue_writer_and_refused_for_candidate(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    writer = _make_writer(client, postgres_sessions, "cadmin2@example.com", "admin")
    token = writer["access_token"]
    r = client.post(
        "/api/interview/criteria",
        headers=_auth_headers(token),
        json={"name": "To edit", "max_score": 10.0},
    )
    assert r.status_code == 201
    cid = r.json()["id"]
    r_up = client.put(
        f"/api/interview/criteria/{cid}",
        headers=_auth_headers(token),
        json={"name": "Edited", "max_score": 15.0},
    )
    assert r_up.status_code == 200, r_up.text
    assert r_up.json()["name"] == "Edited"
    assert r_up.json()["max_score"] == 15.0
    assert client.put(
        f"/api/interview/criteria/{cid}",
        headers=_auth_headers(token),
        json={"max_score": 0.0},
    ).status_code == 422
    assert client.put(
        f"/api/interview/criteria/{cid}",
        headers=_auth_headers(token),
        json={"name": "   "},
    ).status_code == 400
    cand = _make_candidate(client, "ccand-edit@example.com")
    assert client.put(
        f"/api/interview/criteria/{cid}",
        headers=_auth_headers(cand["access_token"]),
        json={"name": "Nope"},
    ).status_code == 403


def test_criteria_toggle_active_as_catalogue_writer(epic23_app, fake_redis, postgres_sessions):
    client = epic23_app(fake_redis, postgres_sessions)
    writer = _make_writer(client, postgres_sessions, "cadmin-toggle@example.com", "admin")
    token = writer["access_token"]
    r = client.post(
        "/api/interview/criteria",
        headers=_auth_headers(token),
        json={"name": "Toggle", "max_score": 10.0, "is_active": True},
    )
    assert r.status_code == 201
    cid = r.json()["id"]
    r_tog = client.patch(
        f"/api/interview/criteria/{cid}/toggle-active",
        headers=_auth_headers(token),
    )
    assert r_tog.status_code == 200, r_tog.text
    assert r_tog.json()["is_active"] is False
    r_tog2 = client.patch(
        f"/api/interview/criteria/{cid}/toggle-active",
        headers=_auth_headers(token),
    )
    assert r_tog2.status_code == 200
    assert r_tog2.json()["is_active"] is True


def test_criteria_soft_delete_admin_only(epic23_app, fake_redis, postgres_sessions):
    client = epic23_app(fake_redis, postgres_sessions)
    admin = _make_writer(client, postgres_sessions, "cadmin-del@example.com", "admin")
    token_admin = admin["access_token"]
    r = client.post(
        "/api/interview/criteria",
        headers=_auth_headers(token_admin),
        json={"name": "To delete", "max_score": 10.0, "is_active": True},
    )
    assert r.status_code == 201
    cid = r.json()["id"]
    rn = _make_writer(client, postgres_sessions, "crn-del@example.com", "responsable_nau")
    assert client.delete(
        f"/api/interview/criteria/{cid}",
        headers=_auth_headers(rn["access_token"]),
    ).status_code == 403
    r_del = client.delete(
        f"/api/interview/criteria/{cid}",
        headers=_auth_headers(token_admin),
    )
    assert r_del.status_code == 200, r_del.text
    assert r_del.json()["is_active"] is False
    cand = _make_candidate(client, "ccand-after-del@example.com")
    listed = client.get("/api/interview/criteria?active=false", headers=_auth_headers(cand["access_token"]))
    assert listed.status_code == 200
    match = [c for c in listed.json() if c["id"] == cid]
    assert match == []
    staff_listed = client.get(
        "/api/interview/criteria?active=false",
        headers=_auth_headers(token_admin),
    )
    match = [c for c in staff_listed.json() if c["id"] == cid]
    assert match and match[0]["is_active"] is False
    repeated = client.delete(
        f"/api/interview/criteria/{cid}",
        headers=_auth_headers(token_admin),
    )
    assert repeated.status_code == 200
    assert repeated.json()["is_active"] is False

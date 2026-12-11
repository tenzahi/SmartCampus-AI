from sqlalchemy import text

from epic23_test_support import (
    jwt_headers,
    login_candidate,
    register_candidate,
    set_user_role,
)


def _seed_programme(sqlite_sessions, programme_id: int = 1) -> None:
    with sqlite_sessions() as db:
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS programmes (
                    id INTEGER PRIMARY KEY,
                    etablissement VARCHAR(100) NOT NULL,
                    nom VARCHAR(200) NOT NULL,
                    niveau VARCHAR(100) NOT NULL,
                    description TEXT
                )
                """
            )
        )
        db.execute(
            text(
                """
                INSERT INTO programmes (id, etablissement, nom, niveau, description)
                VALUES (:id, 'IIT', 'Cycle Ingénieur Informatique', 'Ingénieur', 'Formation')
                """
            ),
            {"id": programme_id},
        )
        db.commit()


def test_preinscription_lifecycle_routes(epic23_app, fake_redis, sqlite_sessions):
    _seed_programme(sqlite_sessions, 1)
    client = epic23_app(fake_redis)

    register_candidate(client, "pre-cand@example.com")
    token = login_candidate(client, "pre-cand@example.com")["access_token"]

    created = client.post(
        "/api/preinscriptions",
        headers=jwt_headers(token),
        json={
            "programme_id": 1,
            "academic_year": "2026-2027",
            "first_name": "Amira",
        },
    )
    assert created.status_code == 201, created.text
    pre_id = created.json()["id"]
    assert created.json()["status"] == "draft"

    # Soumission incomplète -> 422
    incomplete = client.post(
        f"/api/preinscriptions/{pre_id}/submit",
        headers=jwt_headers(token),
    )
    assert incomplete.status_code == 422

    # Complétion du brouillon -> 200
    patched = client.patch(
        f"/api/preinscriptions/{pre_id}",
        headers=jwt_headers(token),
        json={
            "last_name": "Ben Ali",
            "email": "amira@example.com",
            "phone": "+21620000000",
            "nationality": "Tunisienne",
            "education_level": "Licence",
            "origin_institution": "FST",
        },
    )
    assert patched.status_code == 200, patched.text

    # Soumission complète -> 200
    submitted = client.post(
        f"/api/preinscriptions/{pre_id}/submit",
        headers=jwt_headers(token),
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "submitted"

    # Modification interdite après soumission -> 409
    locked = client.patch(
        f"/api/preinscriptions/{pre_id}",
        headers=jwt_headers(token),
        json={"first_name": "Autre"},
    )
    assert locked.status_code == 409

    # Décision par responsable_nau
    rev = register_candidate(client, "pre-rev@example.com")
    set_user_role(sqlite_sessions, rev["user_id"], "responsable_nau")
    rev_token = login_candidate(client, "pre-rev@example.com")["access_token"]

    review_list = client.get(
        "/api/preinscriptions/review",
        headers=jwt_headers(rev_token),
    )
    assert review_list.status_code == 200, review_list.text
    assert any(item["id"] == pre_id for item in review_list.json())

    decided = client.put(
        f"/api/preinscriptions/review/{pre_id}/decision",
        headers=jwt_headers(rev_token),
        json={"decision": "accepted", "comment": "Validé"},
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["status"] == "accepted"


def test_preinscription_isolation_and_rbac(epic23_app, fake_redis, sqlite_sessions):
    _seed_programme(sqlite_sessions, 1)
    client = epic23_app(fake_redis)

    assert client.get("/api/preinscriptions").status_code == 401

    register_candidate(client, "owner-pre@example.com")
    owner_token = login_candidate(client, "owner-pre@example.com")["access_token"]
    register_candidate(client, "other-pre@example.com")
    other_token = login_candidate(client, "other-pre@example.com")["access_token"]

    created = client.post(
        "/api/preinscriptions",
        headers=jwt_headers(owner_token),
        json={"programme_id": 1, "academic_year": "2026-2027"},
    )
    pre_id = created.json()["id"]

    assert (
        client.get(
            f"/api/preinscriptions/{pre_id}",
            headers=jwt_headers(other_token),
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/preinscriptions/{pre_id}",
            headers=jwt_headers(other_token),
            json={"first_name": "Piraté"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            "/api/preinscriptions/review",
            headers=jwt_headers(owner_token),
        ).status_code
        == 403
    )


def test_preinscription_review_detail_returns_persisted_data_and_catalogue_labels(
    epic23_app, fake_redis, sqlite_sessions
):
    _seed_programme(sqlite_sessions, 1)
    client = epic23_app(fake_redis)

    owner = register_candidate(client, "detail-owner@example.com")
    owner_token = login_candidate(client, "detail-owner@example.com")["access_token"]
    created = client.post(
        "/api/preinscriptions",
        headers=jwt_headers(owner_token),
        json={
            "programme_id": 1,
            "academic_year": "2026-2027",
            "first_name": "Nadia",
            "last_name": "Test",
            "email": "nadia@example.com",
            "phone": "+21620000000",
            "nationality": "Tunisienne",
            "education_level": "Licence",
            "origin_institution": "Université Exemple",
            "motivation": "Projet académique",
        },
    )
    assert created.status_code == 201, created.text
    preinscription_id = created.json()["id"]
    submitted = client.post(
        f"/api/preinscriptions/{preinscription_id}/submit",
        headers=jwt_headers(owner_token),
    )
    assert submitted.status_code == 200, submitted.text

    reviewer = register_candidate(client, "detail-reviewer@example.com")
    set_user_role(sqlite_sessions, reviewer["user_id"], "responsable_nau")
    reviewer_token = login_candidate(client, "detail-reviewer@example.com")["access_token"]

    response = client.get(
        f"/api/preinscriptions/review/{preinscription_id}",
        headers=jwt_headers(reviewer_token),
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["first_name"] == "Nadia"
    assert data["last_name"] == "Test"
    assert data["email"] == "nadia@example.com"
    assert data["formation"]["id"] == 1
    assert data["formation"]["nom"]
    assert data["status"] == "submitted"
    assert data["documents_available"] is False
    assert "password_hash" not in data
    assert "token" not in data


def test_preinscription_review_detail_enforces_rbac_and_not_found(
    epic23_app, fake_redis, sqlite_sessions
):
    _seed_programme(sqlite_sessions, 1)
    client = epic23_app(fake_redis)
    candidate = register_candidate(client, "detail-rbac-candidate@example.com")
    candidate_token = login_candidate(client, "detail-rbac-candidate@example.com")["access_token"]
    owner = register_candidate(client, "detail-rbac-owner@example.com")
    owner_token = login_candidate(client, "detail-rbac-owner@example.com")["access_token"]
    created = client.post(
        "/api/preinscriptions",
        headers=jwt_headers(owner_token),
        json={"programme_id": 1, "academic_year": "2026-2027"},
    )
    assert created.status_code == 201, created.text
    other_candidate_dossier_id = created.json()["id"]

    assert (
        client.get(
            f"/api/preinscriptions/review/{other_candidate_dossier_id}",
            headers=jwt_headers(candidate_token),
        ).status_code
        == 403
    )

    reviewer = register_candidate(client, "detail-rbac-reviewer@example.com")
    set_user_role(sqlite_sessions, reviewer["user_id"], "responsable_nau")
    reviewer_token = login_candidate(client, "detail-rbac-reviewer@example.com")["access_token"]
    assert (
        client.get(
            "/api/preinscriptions/review/999999",
            headers=jwt_headers(reviewer_token),
        ).status_code
        == 404
    )

    admin = register_candidate(client, "detail-rbac-admin@example.com")
    set_user_role(sqlite_sessions, admin["user_id"], "admin")
    admin_token = login_candidate(client, "detail-rbac-admin@example.com")["access_token"]
    assert (
        client.get(
            "/api/preinscriptions/review/999999",
            headers=jwt_headers(admin_token),
        ).status_code
        == 403
    )

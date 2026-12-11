from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.db.models import EquivalenceRequest, User
from app.services.equivalence_comparison_service import (
    EquivalenceComparisonService,
)
from epic23_test_support import (
    jwt_headers,
    login_candidate,
    register_candidate,
    set_user_role,
)


REQUEST_PAYLOAD = {
    "origin_institution": "Université Exemple",
    "origin_country": "Tunisie",
    "origin_degree": "Licence en informatique",
    "origin_level": "Licence",
    "graduation_year": 2024,
}


def _login(client, email="candidate@example.com"):
    register_candidate(client, email)
    return login_candidate(client, email)["access_token"]


def _create_request(client, token, payload=None):
    return client.post(
        "/api/equivalences",
        headers=jwt_headers(token),
        json=payload or REQUEST_PAYLOAD,
    )


def test_candidat_authentifie_cree_un_dossier_associe_a_son_compte(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis)
    registration = register_candidate(client)
    token = login_candidate(client)["access_token"]

    response = _create_request(client, token)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["origin_institution"] == REQUEST_PAYLOAD["origin_institution"]
    assert body["origin_country"] == REQUEST_PAYLOAD["origin_country"]
    assert body["origin_degree"] == REQUEST_PAYLOAD["origin_degree"]
    assert body["origin_level"] == REQUEST_PAYLOAD["origin_level"]
    assert body["graduation_year"] == REQUEST_PAYLOAD["graduation_year"]
    assert body["status"] == "draft"

    with sqlite_sessions() as db:
        request = db.get(EquivalenceRequest, body["id"])
        assert request is not None
        assert request.user_id == registration["user_id"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/api/equivalences"),
        ("get", "/api/equivalences"),
        ("get", "/api/equivalences/1"),
        ("post", "/api/equivalences/1/compare"),
        (
            "post",
            "/api/equivalences/1/reports",
        ),
        ("get", "/api/equivalences/1/reports"),
        ("get", "/api/equivalences/1/reports/1"),
    ],
)
def test_routes_refusent_un_utilisateur_non_authentifie(
    epic23_app, fake_redis, method, path
):
    client = epic23_app(fake_redis)
    payload = REQUEST_PAYLOAD
    if path.endswith("/reports"):
        payload = {"programme_pedagogique_id": 12}
    response = client.request(
        method,
        path,
        json=payload if method == "post" else None,
    )

    assert response.status_code == 401


def test_routes_refusent_un_role_autre_que_candidate(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis)
    registration = register_candidate(client)
    candidate_token = login_candidate(client)["access_token"]
    created = _create_request(client, candidate_token)
    assert created.status_code == 201, created.text

    set_user_role(
        sqlite_sessions,
        registration["user_id"],
        "responsable_nau",
    )
    non_candidate_token = login_candidate(client)["access_token"]

    attempts = [
        _create_request(client, non_candidate_token),
        client.get(
            "/api/equivalences",
            headers=jwt_headers(non_candidate_token),
        ),
        client.get(
            f"/api/equivalences/{created.json()['id']}",
            headers=jwt_headers(non_candidate_token),
        ),
        client.post(
            f"/api/equivalences/{created.json()['id']}/compare",
            headers=jwt_headers(non_candidate_token),
            json={"programme_pedagogique_id": 1},
        ),
        client.post(
            f"/api/equivalences/{created.json()['id']}/reports",
            headers=jwt_headers(non_candidate_token),
            json={"programme_pedagogique_id": 12},
        ),
        client.get(
            f"/api/equivalences/{created.json()['id']}/reports",
            headers=jwt_headers(non_candidate_token),
        ),
        client.get(
            f"/api/equivalences/{created.json()['id']}/reports/1",
            headers=jwt_headers(non_candidate_token),
        ),
    ]

    assert [response.status_code for response in attempts] == [
        403,
        403,
        403,
        403,
        403,
        403,
        403,
    ]


def test_liste_limitee_aux_dossiers_du_candidat(epic23_app, fake_redis):
    client = epic23_app(fake_redis)
    first_token = _login(client, "first@example.com")
    second_token = _login(client, "second@example.com")

    first_request = _create_request(client, first_token)
    second_request = _create_request(client, second_token)
    assert first_request.status_code == 201, first_request.text
    assert second_request.status_code == 201, second_request.text

    response = client.get(
        "/api/equivalences",
        headers=jwt_headers(first_token),
    )

    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()] == [
        first_request.json()["id"]
    ]


def test_candidat_ne_peut_pas_consulter_le_dossier_dun_autre(
    epic23_app, fake_redis
):
    client = epic23_app(fake_redis)
    owner_token = _login(client, "owner@example.com")
    other_token = _login(client, "other@example.com")
    created = _create_request(client, owner_token)
    assert created.status_code == 201, created.text

    response = client.get(
        f"/api/equivalences/{created.json()['id']}",
        headers=jwt_headers(other_token),
    )

    assert response.status_code == 404
    report_list = client.get(
        f"/api/equivalences/{created.json()['id']}/reports",
        headers=jwt_headers(other_token),
    )
    assert report_list.status_code == 404
    report_generation = client.post(
        f"/api/equivalences/{created.json()['id']}/reports",
        headers=jwt_headers(other_token),
        json={"programme_pedagogique_id": 12},
    )
    assert report_generation.status_code == 404
    comparison = client.post(
        f"/api/equivalences/{created.json()['id']}/compare",
        headers=jwt_headers(other_token),
        json={"programme_pedagogique_id": 1},
    )
    assert comparison.status_code == 404


def test_identifiant_inexistant_renvoie_404(epic23_app, fake_redis):
    client = epic23_app(fake_redis)
    token = _login(client)

    response = client.get(
        "/api/equivalences/999999",
        headers=jwt_headers(token),
    )

    assert response.status_code == 404


def test_user_id_fourni_dans_le_corps_est_rejete(epic23_app, fake_redis):
    client = epic23_app(fake_redis)
    token = _login(client)
    payload = {**REQUEST_PAYLOAD, "user_id": 999}

    response = _create_request(client, token, payload)

    assert response.status_code == 422
    assert "user_id" in response.text


def test_liste_retourne_un_tableau_vide_sans_dossier(epic23_app, fake_redis):
    client = epic23_app(fake_redis)
    token = _login(client)

    response = client.get(
        "/api/equivalences",
        headers=jwt_headers(token),
    )

    assert response.status_code == 200
    assert response.json() == []


def test_comparaison_sa71_valide_renvoie_200(
    epic23_app,
    fake_redis,
    monkeypatch,
):
    client = epic23_app(fake_redis)
    token = _login(client, "sa71-valid@example.com")
    request_response = _create_request(client, token)
    request_id = request_response.json()["id"]

    def fake_compare(db, compared_request_id, user_id, programme_id):
        assert compared_request_id == request_id
        assert programme_id == 12
        return EquivalenceComparisonService.compare_course_sets(
            request_id=request_id,
            programme_pedagogique_id=programme_id,
            programme_name="Cycle ingénieur informatique",
            academic_year="2026-2027",
            candidate_courses=[
                SimpleNamespace(
                    id=1,
                    course_name="Algorithmique",
                    course_code="ALG101",
                    credits=Decimal("5"),
                    hours=Decimal("45"),
                    extracted_data={},
                    correction_status="confirmed",
                )
            ],
            official_courses=[
                {
                    "id": 101,
                    "nom": "Algorithmique",
                    "code": "INF101",
                    "credits": 5,
                    "volume_horaire": 45,
                    "description": None,
                    "competences": None,
                }
            ],
        )

    monkeypatch.setattr(
        EquivalenceComparisonService,
        "compare_for_user",
        staticmethod(fake_compare),
    )
    response = client.post(
        f"/api/equivalences/{request_id}/compare",
        headers=jwt_headers(token),
        json={"programme_pedagogique_id": 12},
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "compared"
    assert response.json()["overall_score"] == 100


def test_comparaison_sa71_requete_invalide_renvoie_422(
    epic23_app,
    fake_redis,
):
    client = epic23_app(fake_redis)
    token = _login(client, "sa71-invalid@example.com")
    request_response = _create_request(client, token)
    request_id = request_response.json()["id"]

    response = client.post(
        f"/api/equivalences/{request_id}/compare",
        headers=jwt_headers(token),
        json={"programme_pedagogique_id": 0},
    )

    assert response.status_code == 422


def _report_comparison(request_id, programme_id, *, insufficient=False):
    candidates = []
    official = []
    if not insufficient:
        candidates = [
            SimpleNamespace(
                id=1,
                course_name="Algorithmique",
                course_code="ALG101",
                credits=Decimal("5"),
                hours=Decimal("45"),
                extracted_data={},
                correction_status="confirmed",
            )
        ]
        official = [
            {
                "id": 101,
                "nom": "Algorithmique",
                "code": "INF101",
                "credits": 5,
                "volume_horaire": 45,
                "description": None,
                "competences": None,
            }
        ]
    return EquivalenceComparisonService.compare_course_sets(
        request_id=request_id,
        programme_pedagogique_id=programme_id,
        programme_name="Cycle ingénieur",
        academic_year="2026-2027",
        candidate_courses=candidates,
        official_courses=official,
    )


def test_api_sa72_generation_consultation_et_decision_humaine(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    client = epic23_app(fake_redis)
    owner_registration = register_candidate(client, "sa72-owner@example.com")
    owner_token = login_candidate(client, "sa72-owner@example.com")[
        "access_token"
    ]
    request_response = _create_request(client, owner_token)
    assert request_response.status_code == 201, request_response.text
    request_id = request_response.json()["id"]

    def fake_compare(db, compared_request_id, user_id, programme_id):
        assert compared_request_id == request_id
        assert user_id == owner_registration["user_id"]
        return _report_comparison(compared_request_id, programme_id)

    monkeypatch.setattr(
        EquivalenceComparisonService,
        "compare_for_user",
        staticmethod(fake_compare),
    )
    generated = client.post(
        f"/api/equivalences/{request_id}/reports",
        headers=jwt_headers(owner_token),
        json={"programme_pedagogique_id": 12},
    )
    assert generated.status_code == 201, generated.text
    report_body = generated.json()
    report_id = report_body["id"]
    assert report_body["status"] == "à examiner"
    assert report_body["comparison"]["overall_score"] == 100
    assert report_body["decision_history"] == []

    owner_read = client.get(
        f"/api/equivalences/{request_id}/reports/{report_id}",
        headers=jwt_headers(owner_token),
    )
    assert owner_read.status_code == 200, owner_read.text

    other_token = _login(client, "sa72-other@example.com")
    denied_read = client.get(
        f"/api/equivalences/{request_id}/reports/{report_id}",
        headers=jwt_headers(other_token),
    )
    assert denied_read.status_code == 404

    register_candidate(client, "sa72-reviewer@example.com")
    with sqlite_sessions() as db:
        reviewer_id = db.scalar(
            select(User.id).where(User.email == "sa72-reviewer@example.com")
        )
    assert reviewer_id is not None
    set_user_role(sqlite_sessions, reviewer_id, "responsable_nau")
    reviewer_token = login_candidate(
        client,
        "sa72-reviewer@example.com",
    )["access_token"]

    review_queue = client.get(
        "/api/equivalences/review/reports",
        params={"report_status": "à examiner"},
        headers=jwt_headers(reviewer_token),
    )
    assert review_queue.status_code == 200, review_queue.text
    assert [item["id"] for item in review_queue.json()] == [report_id]

    reviewer_read = client.get(
        f"/api/equivalences/review/reports/{report_id}",
        headers=jwt_headers(reviewer_token),
    )
    assert reviewer_read.status_code == 200, reviewer_read.text

    decision = client.put(
        f"/api/equivalences/review/reports/{report_id}/decision",
        headers=jwt_headers(reviewer_token),
        json={"decision": "validé", "comment": "Relevé vérifié."},
    )
    assert decision.status_code == 200, decision.text
    decision_body = decision.json()
    assert decision_body["status"] == "validé"
    assert decision_body["decision_by_user_id"] == reviewer_id
    assert len(decision_body["decision_history"]) == 1
    assert decision_body["decision_history"][0]["reviewer_name"] == (
        "Candidate Test"
    )

    candidate_decision = client.put(
        f"/api/equivalences/review/reports/{report_id}/decision",
        headers=jwt_headers(owner_token),
        json={"decision": "refusé"},
    )
    assert candidate_decision.status_code == 403


def test_api_interdit_de_valider_un_catalogue_insuffisant(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    client = epic23_app(fake_redis)
    owner_token = _login(client, "sa72-insufficient@example.com")
    request_response = _create_request(client, owner_token)
    request_id = request_response.json()["id"]

    monkeypatch.setattr(
        EquivalenceComparisonService,
        "compare_for_user",
        staticmethod(
            lambda db, compared_request_id, user_id, programme_id: (
                _report_comparison(
                    compared_request_id,
                    programme_id,
                    insufficient=True,
                )
            )
        ),
    )
    generated = client.post(
        f"/api/equivalences/{request_id}/reports",
        headers=jwt_headers(owner_token),
        json={"programme_pedagogique_id": 12},
    )
    assert generated.status_code == 201, generated.text
    report_id = generated.json()["id"]

    register_candidate(client, "sa72-insufficient-reviewer@example.com")
    with sqlite_sessions() as db:
        reviewer_id = db.scalar(
            select(User.id).where(
                User.email == "sa72-insufficient-reviewer@example.com"
            )
        )
    assert reviewer_id is not None
    set_user_role(sqlite_sessions, reviewer_id, "responsable_nau")
    reviewer_token = login_candidate(
        client,
        "sa72-insufficient-reviewer@example.com",
    )["access_token"]
    decision = client.put(
        f"/api/equivalences/review/reports/{report_id}/decision",
        headers=jwt_headers(reviewer_token),
        json={"decision": "validé"},
    )

    assert decision.status_code == 409


def test_details_dun_dossier_proprietaire(epic23_app, fake_redis):
    client = epic23_app(fake_redis)
    token = _login(client)
    created = _create_request(client, token)
    assert created.status_code == 201, created.text

    response = client.get(
        f"/api/equivalences/{created.json()['id']}",
        headers=jwt_headers(token),
    )

    assert response.status_code == 200, response.text
    assert response.json()["id"] == created.json()["id"]


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("get", "/api/equivalences/review/reports", None),
        ("get", "/api/equivalences/review/reports/999", None),
        (
            "put",
            "/api/equivalences/review/reports/999/decision",
            {"decision": "validé"},
        ),
    ],
)
def test_routes_review_refusent_sans_jwt(
    epic23_app,
    fake_redis,
    method,
    path,
    payload,
):
    client = epic23_app(fake_redis)
    response = client.request(method, path, json=payload)
    assert response.status_code == 401


@pytest.mark.parametrize("role", ["candidate", "admin"])
def test_routes_review_refusent_candidate_et_admin(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    role,
):
    client = epic23_app(fake_redis)
    registration = register_candidate(client, f"{role}@example.com")
    set_user_role(sqlite_sessions, registration["user_id"], role)
    token = login_candidate(client, f"{role}@example.com")["access_token"]

    response = client.get(
        "/api/equivalences/review/reports",
        headers=jwt_headers(token),
    )
    detail = client.get(
        "/api/equivalences/review/reports/999",
        headers=jwt_headers(token),
    )
    decision = client.put(
        "/api/equivalences/review/reports/999/decision",
        headers=jwt_headers(token),
        json={"decision": "validé"},
    )
    attempts = [response, detail, decision]
    assert [item.status_code for item in attempts] == [403, 403, 403]


def test_decisions_api_repetition_opposition_historique_et_404(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    client = epic23_app(fake_redis)
    owner_token = _login(client, "sa72-history-owner@example.com")
    request_response = _create_request(client, owner_token)
    request_id = request_response.json()["id"]

    monkeypatch.setattr(
        EquivalenceComparisonService,
        "compare_for_user",
        staticmethod(
            lambda db, compared_request_id, user_id, programme_id:
            _report_comparison(compared_request_id, programme_id)
        ),
    )
    generated = client.post(
        f"/api/equivalences/{request_id}/reports",
        headers=jwt_headers(owner_token),
        json={"programme_pedagogique_id": 12},
    )
    report_id = generated.json()["id"]

    register_candidate(client, "sa72-history-reviewer@example.com")
    with sqlite_sessions() as db:
        reviewer_id = db.scalar(
            select(User.id).where(
                User.email == "sa72-history-reviewer@example.com"
            )
        )
    set_user_role(sqlite_sessions, reviewer_id, "responsable_nau")
    reviewer_token = login_candidate(
        client,
        "sa72-history-reviewer@example.com",
    )["access_token"]

    validated = client.put(
        f"/api/equivalences/review/reports/{report_id}/decision",
        headers=jwt_headers(reviewer_token),
        json={"decision": "validé", "comment": "Validé."},
    )
    assert validated.status_code == 200, validated.text

    repeated = client.put(
        f"/api/equivalences/review/reports/{report_id}/decision",
        headers=jwt_headers(reviewer_token),
        json={"decision": "validé", "comment": "Répété."},
    )
    assert repeated.status_code == 409

    refused = client.put(
        f"/api/equivalences/review/reports/{report_id}/decision",
        headers=jwt_headers(reviewer_token),
        json={"decision": "refusé", "comment": "Corrigé."},
    )
    assert refused.status_code == 200, refused.text
    history = refused.json()["decision_history"]
    assert [item["previous_status"] for item in history] == [
        "à examiner",
        "validé",
    ]

    missing = client.put(
        "/api/equivalences/review/reports/999999/decision",
        headers=jwt_headers(reviewer_token),
        json={"decision": "validé"},
    )
    assert missing.status_code == 404


def test_decision_invalide_reponse_422(
    epic23_app,
    fake_redis,
    sqlite_sessions,
):
    client = epic23_app(fake_redis)
    register_candidate(client, "sa72-invalid-decision-reviewer@example.com")
    with sqlite_sessions() as db:
        reviewer_id = db.scalar(
            select(User.id).where(
                User.email == "sa72-invalid-decision-reviewer@example.com"
            )
        )
    set_user_role(
        sqlite_sessions,
        reviewer_id,
        "responsable_nau",
    )
    token = login_candidate(
        client,
        "sa72-invalid-decision-reviewer@example.com",
    )["access_token"]
    response = client.put(
        "/api/equivalences/review/reports/1/decision",
        headers=jwt_headers(token),
        json={"decision": "en attente"},
    )
    assert response.status_code == 422


def test_responsable_ne_peut_pas_decider_son_propre_dossier(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    client = epic23_app(fake_redis)
    owner_registration = register_candidate(
        client,
        "sa72-self-review-owner@example.com",
    )
    owner_token = login_candidate(
        client,
        "sa72-self-review-owner@example.com",
    )["access_token"]
    request_response = _create_request(client, owner_token)
    request_id = request_response.json()["id"]

    monkeypatch.setattr(
        EquivalenceComparisonService,
        "compare_for_user",
        staticmethod(
            lambda db, compared_request_id, user_id, programme_id:
            _report_comparison(compared_request_id, programme_id)
        ),
    )
    generated = client.post(
        f"/api/equivalences/{request_id}/reports",
        headers=jwt_headers(owner_token),
        json={"programme_pedagogique_id": 12},
    )
    report_id = generated.json()["id"]
    set_user_role(
        sqlite_sessions,
        owner_registration["user_id"],
        "responsable_nau",
    )
    owner_reviewer_token = login_candidate(
        client,
        "sa72-self-review-owner@example.com",
    )["access_token"]
    response = client.put(
        f"/api/equivalences/review/reports/{report_id}/decision",
        headers=jwt_headers(owner_reviewer_token),
        json={"decision": "validé"},
    )
    assert response.status_code == 403


@pytest.mark.parametrize(
    "comparison_status",
    ["no_candidate_courses", "insufficient_candidate_data"],
)
def test_api_blocage_validation_comparaison_insuffisante(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
    comparison_status,
):
    client = epic23_app(fake_redis)
    owner_token = _login(client, f"sa72-{comparison_status}@example.com")
    request_response = _create_request(client, owner_token)
    request_id = request_response.json()["id"]

    monkeypatch.setattr(
        EquivalenceComparisonService,
        "compare_for_user",
        staticmethod(
            lambda db, compared_request_id, user_id, programme_id:
            EquivalenceComparisonService.compare_course_sets(
                request_id=compared_request_id,
                programme_pedagogique_id=programme_id,
                programme_name="Cycle ingénieur",
                academic_year="2026-2027",
                candidate_courses=[],
                official_courses=[],
            )
            if comparison_status == "no_candidate_courses"
            else EquivalenceComparisonService.compare_course_sets(
                request_id=compared_request_id,
                programme_pedagogique_id=programme_id,
                programme_name="Cycle ingénieur",
                academic_year="2026-2027",
                candidate_courses=[
                    SimpleNamespace(
                        id=1,
                        course_name=None,
                        course_code="UNKNOWN",
                        credits=None,
                        hours=None,
                        extracted_data={},
                        correction_status="confirmed",
                    )
                ],
                official_courses=[
                    {
                        "id": 101,
                        "nom": "Algorithmique",
                        "code": "INFO101",
                        "credits": 5,
                        "volume_horaire": 45,
                        "description": None,
                        "competences": None,
                    }
                ],
            )
        ),
    )
    generated = client.post(
        f"/api/equivalences/{request_id}/reports",
        headers=jwt_headers(owner_token),
        json={"programme_pedagogique_id": 12},
    )
    assert generated.status_code == 201, generated.text

    register_candidate(client, f"{comparison_status}-reviewer@example.com")
    with sqlite_sessions() as db:
        reviewer_id = db.scalar(
            select(User.id).where(
                User.email == f"{comparison_status}-reviewer@example.com"
            )
        )
    set_user_role(sqlite_sessions, reviewer_id, "responsable_nau")
    reviewer_token = login_candidate(
        client,
        f"{comparison_status}-reviewer@example.com",
    )["access_token"]
    response = client.put(
        f"/api/equivalences/review/reports/{generated.json()['id']}/decision",
        headers=jwt_headers(reviewer_token),
        json={"decision": "validé"},
    )
    assert response.status_code == 409


def test_pagination_rapports_dossier_et_ordre_decroissant(
    epic23_app,
    fake_redis,
    monkeypatch,
):
    client = epic23_app(fake_redis)
    token = _login(client, "sa72-pagination@example.com")
    request_response = _create_request(client, token)
    request_id = request_response.json()["id"]
    monkeypatch.setattr(
        EquivalenceComparisonService,
        "compare_for_user",
        staticmethod(
            lambda db, compared_request_id, user_id, programme_id:
            _report_comparison(compared_request_id, programme_id)
        ),
    )

    generated_ids = []
    for _ in range(3):
        generated = client.post(
            f"/api/equivalences/{request_id}/reports",
            headers=jwt_headers(token),
            json={"programme_pedagogique_id": 12},
        )
        assert generated.status_code == 201, generated.text
        generated_ids.append(generated.json()["id"])

    listed = client.get(
        f"/api/equivalences/{request_id}/reports",
        headers=jwt_headers(token),
        params={"skip": 1, "limit": 1},
    )
    assert listed.status_code == 200, listed.text
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == sorted(generated_ids, reverse=True)[1]

    too_large = client.get(
        f"/api/equivalences/{request_id}/reports",
        headers=jwt_headers(token),
        params={"limit": 101},
    )
    assert too_large.status_code == 422


def test_review_report_inexistant_renvoie_404(
    epic23_app,
    fake_redis,
    sqlite_sessions,
):
    """GET /api/equivalences/review/reports/{report_id} avec ID inexistant : 404."""
    client = epic23_app(fake_redis)
    register_candidate(client, "reviewer-404@example.com")
    with sqlite_sessions() as db:
        reviewer_id = db.scalar(
            select(User.id).where(User.email == "reviewer-404@example.com")
        )
    set_user_role(sqlite_sessions, reviewer_id, "responsable_nau")
    reviewer_token = login_candidate(
        client, "reviewer-404@example.com"
    )["access_token"]

    response = client.get(
        "/api/equivalences/review/reports/999999",
        headers=jwt_headers(reviewer_token),
    )
    assert response.status_code == 404


def test_candidat_ne_peut_pas_consulter_rapport_dautre_dossier_meme_candidat(
    epic23_app,
    fake_redis,
    monkeypatch,
):
    """GET /api/equivalences/{request_id}/reports/{report_id} avec un rapport
    appartenant à un autre dossier du même candidat : 404."""
    client = epic23_app(fake_redis)
    token = _login(client, "same-candidate@example.com")

    # Premier dossier
    request1 = _create_request(client, token)
    request1_id = request1.json()["id"]

    # Deuxième dossier
    request2 = _create_request(client, token)
    request2_id = request2.json()["id"]

    monkeypatch.setattr(
        EquivalenceComparisonService,
        "compare_for_user",
        staticmethod(
            lambda db, compared_request_id, user_id, programme_id:
            _report_comparison(compared_request_id, programme_id)
        ),
    )

    # Générer un rapport pour le premier dossier
    report1 = client.post(
        f"/api/equivalences/{request1_id}/reports",
        headers=jwt_headers(token),
        json={"programme_pedagogique_id": 12},
    )
    assert report1.status_code == 201, report1.text
    report1_id = report1.json()["id"]

    # Tenter d'accéder au rapport du dossier 1 via l'URL du dossier 2
    response = client.get(
        f"/api/equivalences/{request2_id}/reports/{report1_id}",
        headers=jwt_headers(token),
    )
    assert response.status_code == 404


def test_pagination_review_reports_skip_limit_ordre_decroissant(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    """Pagination de /api/equivalences/review/reports : skip, limit,
    limite maximale et ordre décroissant."""
    client = epic23_app(fake_redis)

    # Créer un reviewer
    register_candidate(client, "reviewer-pagination@example.com")
    with sqlite_sessions() as db:
        reviewer_id = db.scalar(
            select(User.id).where(User.email == "reviewer-pagination@example.com")
        )
    set_user_role(sqlite_sessions, reviewer_id, "responsable_nau")
    reviewer_token = login_candidate(
        client, "reviewer-pagination@example.com"
    )["access_token"]

    # Créer plusieurs candidats avec des rapports
    def create_report_for_candidate(email):
        cand_token = _login(client, email)
        req = _create_request(client, cand_token)
        req_id = req.json()["id"]
        monkeypatch.setattr(
            EquivalenceComparisonService,
            "compare_for_user",
            staticmethod(
                lambda db, compared_request_id, user_id, programme_id:
                _report_comparison(compared_request_id, programme_id)
            ),
        )
        report = client.post(
            f"/api/equivalences/{req_id}/reports",
            headers=jwt_headers(cand_token),
            json={"programme_pedagogique_id": 12},
        )
        return report.json()["id"]

    # Créer 5 rapports de différents candidats
    report_ids = []
    for i in range(5):
        report_ids.append(create_report_for_candidate(f"cand-pagination-{i}@example.com"))

    # Test skip et limit
    listed = client.get(
        "/api/equivalences/review/reports",
        headers=jwt_headers(reviewer_token),
        params={"skip": 1, "limit": 2},
    )
    assert listed.status_code == 200, listed.text
    items = listed.json()
    assert len(items) == 2
    # Ordre décroissant par date de création (le plus récent en premier)
    expected_ids = sorted(report_ids, reverse=True)[1:3]
    assert [item["id"] for item in items] == expected_ids

    # Test limite maximale (100)
    max_limit = client.get(
        "/api/equivalences/review/reports",
        headers=jwt_headers(reviewer_token),
        params={"limit": 100},
    )
    assert max_limit.status_code == 200, max_limit.text
    assert len(max_limit.json()) == 5

    # Test limite trop grande (101 -> 422)
    too_large = client.get(
        "/api/equivalences/review/reports",
        headers=jwt_headers(reviewer_token),
        params={"limit": 101},
    )
    assert too_large.status_code == 422

    # Test ordre décroissant par défaut (sans skip/limit)
    all_reports = client.get(
        "/api/equivalences/review/reports",
        headers=jwt_headers(reviewer_token),
    )
    assert all_reports.status_code == 200, all_reports.text
    all_ids = [item["id"] for item in all_reports.json()]
    assert all_ids == sorted(report_ids, reverse=True)


def _seed_extracted_course(
    sqlite_sessions,
    request_id: int,
    *,
    course_name: str = "Algorithmique",
    course_code: str = "INFO101",
    credits: Decimal = Decimal("6.00"),
    hours: Decimal = Decimal("45.00"),
    grade: Decimal = Decimal("14.50"),
    description: str = "Structures de données et graphes",
    competencies: list[str] | None = None,
) -> int:
    from app.db.models import EquivalenceDocument, ExtractedCourse

    with sqlite_sessions() as db:
        document = EquivalenceDocument(
            request_id=request_id,
            document_type="course_description",
            original_filename="programme.pdf",
            storage_key="private/programme.pdf",
            size_bytes=1024,
            mime_type="application/pdf",
            sha256="a" * 64,
            status="extracted",
        )
        db.add(document)
        db.flush()

        course = ExtractedCourse(
            document_id=document.id,
            course_name=course_name,
            course_code=course_code,
            credits=credits,
            hours=hours,
            grade=grade,
            extracted_data={
                "description": description,
                "competencies": competencies if competencies is not None else ["Python", "Graphes"],
            },
            correction_status="pending",
        )
        db.add(course)
        db.commit()
        return course.id


def test_consultation_et_correction_nominale_matieres_extraites(
    epic23_app, fake_redis, sqlite_sessions
):
    from app.db.models import ExtractedCourse

    client = epic23_app(fake_redis)
    token = _login(client)
    created = _create_request(client, token)
    request_id = created.json()["id"]
    course_id = _seed_extracted_course(sqlite_sessions, request_id)

    listed = client.get(
        f"/api/equivalences/{request_id}/courses",
        headers=jwt_headers(token),
    )
    assert listed.status_code == 200, listed.text
    courses = listed.json()
    assert len(courses) == 1
    assert courses[0]["id"] == course_id
    assert courses[0]["course_name"] == "Algorithmique"
    assert courses[0]["course_code"] == "INFO101"
    assert Decimal(str(courses[0]["credits"])) == Decimal("6.00")
    assert Decimal(str(courses[0]["hours"])) == Decimal("45.00")
    assert Decimal(str(courses[0]["grade"])) == Decimal("14.50")
    assert courses[0]["description"] == "Structures de données et graphes"
    assert courses[0]["competencies"] == ["Python", "Graphes"]
    assert courses[0]["correction_status"] == "pending"

    patched = client.patch(
        f"/api/equivalences/{request_id}/courses/{course_id}",
        headers=jwt_headers(token),
        json={
            "course_name": "Algorithmique avancée",
            "course_code": "INFO202",
            "credits": 8.5,
            "hours": 60,
            "grade": 16.25,
            "description": "Algorithmes sur les graphes et programmation dynamique",
            "competencies": ["Python", "Programmation dynamique", "Complexité"],
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["course_name"] == "Algorithmique avancée"
    assert body["course_code"] == "INFO202"
    assert Decimal(str(body["credits"])) == Decimal("8.5")
    assert Decimal(str(body["hours"])) == Decimal("60")
    assert Decimal(str(body["grade"])) == Decimal("16.25")
    assert body["description"] == "Algorithmes sur les graphes et programmation dynamique"
    assert body["competencies"] == ["Python", "Programmation dynamique", "Complexité"]
    assert body["correction_status"] == "corrected"

    with sqlite_sessions() as db:
        course = db.get(ExtractedCourse, course_id)
        assert course is not None
        assert course.course_name == "Algorithmique avancée"
        assert course.course_code == "INFO202"
        assert course.credits == Decimal("8.50")
        assert course.hours == Decimal("60.00")
        assert course.grade == Decimal("16.25")
        assert course.extracted_data["description"] == (
            "Algorithmes sur les graphes et programmation dynamique"
        )
        assert course.extracted_data["competencies"] == [
            "Python",
            "Programmation dynamique",
            "Complexité",
        ]
        assert course.correction_status == "corrected"


def test_routes_courses_refusent_sans_jwt_et_role_non_autorise(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis)
    assert client.get("/api/equivalences/1/courses").status_code == 401
    assert client.patch("/api/equivalences/1/courses/1", json={"course_name": "Math"}).status_code == 401

    registration = register_candidate(client, "reviewer@example.com")
    set_user_role(sqlite_sessions, registration["user_id"], "responsable_nau")
    reviewer_token = login_candidate(client, "reviewer@example.com")["access_token"]

    assert (
        client.get(
            "/api/equivalences/1/courses",
            headers=jwt_headers(reviewer_token),
        ).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/equivalences/1/courses/1",
            headers=jwt_headers(reviewer_token),
            json={"course_name": "Math"},
        ).status_code
        == 403
    )


def test_routes_courses_isolation_proprietaire_et_dossier(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis)
    token_owner = _login(client, "owner@example.com")
    token_other = _login(client, "other@example.com")

    req_owner_1 = _create_request(client, token_owner).json()["id"]
    req_owner_2 = _create_request(client, token_owner).json()["id"]
    course_req_1 = _seed_extracted_course(sqlite_sessions, req_owner_1)

    assert (
        client.get(
            f"/api/equivalences/{req_owner_1}/courses",
            headers=jwt_headers(token_other),
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/equivalences/{req_owner_1}/courses/{course_req_1}",
            headers=jwt_headers(token_other),
            json={"course_name": "Piraté"},
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/equivalences/{req_owner_2}/courses/{course_req_1}",
            headers=jwt_headers(token_owner),
            json={"course_name": "Mauvais dossier"},
        ).status_code
        == 404
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"unknown_field": "x"},
        {"document_id": 999},
        {"request_id": 999},
        {"id": 999},
        {"correction_status": "confirmed"},
        {"credits": -1},
        {"hours": -0.5},
        {"grade": -2},
        {"course_name": "   "},
        {"competencies": "Python"},
        {"competencies": [123]},
    ],
)
def test_patch_course_rejette_payloads_invalides(
    epic23_app, fake_redis, sqlite_sessions, payload
):
    client = epic23_app(fake_redis)
    token = _login(client)
    request_id = _create_request(client, token).json()["id"]
    course_id = _seed_extracted_course(sqlite_sessions, request_id)

    response = client.patch(
        f"/api/equivalences/{request_id}/courses/{course_id}",
        headers=jwt_headers(token),
        json=payload,
    )
    assert response.status_code == 422, response.text


def test_patch_partiel_conserve_autres_champs_et_extracted_data(
    epic23_app, fake_redis, sqlite_sessions
):
    from app.db.models import ExtractedCourse

    client = epic23_app(fake_redis)
    token = _login(client)
    request_id = _create_request(client, token).json()["id"]
    course_id = _seed_extracted_course(sqlite_sessions, request_id)

    with sqlite_sessions() as db:
        course = db.get(ExtractedCourse, course_id)
        data = dict(course.extracted_data)
        data["raw_line"] = "INFO101 Algorithmique 6 ECTS"
        course.extracted_data = data
        db.commit()

    response = client.patch(
        f"/api/equivalences/{request_id}/courses/{course_id}",
        headers=jwt_headers(token),
        json={"course_name": "Algorithmique I"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["course_name"] == "Algorithmique I"
    assert body["course_code"] == "INFO101"
    assert Decimal(str(body["credits"])) == Decimal("6.00")
    assert Decimal(str(body["hours"])) == Decimal("45.00")
    assert Decimal(str(body["grade"])) == Decimal("14.50")
    assert body["description"] == "Structures de données et graphes"
    assert body["competencies"] == ["Python", "Graphes"]
    assert body["correction_status"] == "corrected"

    with sqlite_sessions() as db:
        course = db.get(ExtractedCourse, course_id)
        assert course.extracted_data["raw_line"] == "INFO101 Algorithmique 6 ECTS"
        assert course.extracted_data["description"] == "Structures de données et graphes"
        assert course.extracted_data["competencies"] == ["Python", "Graphes"]


def test_patch_vide_renvoie_422_sans_modifier_correction_status(
    epic23_app, fake_redis, sqlite_sessions
):
    from app.db.models import ExtractedCourse

    client = epic23_app(fake_redis)
    token = _login(client)
    request_id = _create_request(client, token).json()["id"]
    course_id = _seed_extracted_course(sqlite_sessions, request_id)

    response = client.patch(
        f"/api/equivalences/{request_id}/courses/{course_id}",
        headers=jwt_headers(token),
        json={},
    )
    assert response.status_code == 422, response.text

    with sqlite_sessions() as db:
        course = db.get(ExtractedCourse, course_id)
        assert course.correction_status == "pending"
        assert course.course_name == "Algorithmique"


def test_get_courses_dossier_vide_renvoie_tableau_vide(epic23_app, fake_redis):
    client = epic23_app(fake_redis)
    token = _login(client)
    request_id = _create_request(client, token).json()["id"]

    response = client.get(
        f"/api/equivalences/{request_id}/courses",
        headers=jwt_headers(token),
    )
    assert response.status_code == 200, response.text
    assert response.json() == []


def test_responsable_consulte_la_liste_et_le_detail_des_dossiers(
    epic23_app,
    fake_redis,
    sqlite_sessions,
):
    client = epic23_app(fake_redis)
    owner = register_candidate(client, "review-request-owner@example.com")
    owner_token = login_candidate(client, "review-request-owner@example.com")[
        "access_token"
    ]
    request = _create_request(client, owner_token)
    assert request.status_code == 201, request.text
    request_id = request.json()["id"]

    reviewer = register_candidate(client, "review-request-reviewer@example.com")
    set_user_role(sqlite_sessions, reviewer["user_id"], "responsable_nau")
    reviewer_token = login_candidate(
        client,
        "review-request-reviewer@example.com",
    )["access_token"]

    listing = client.get(
        "/api/equivalences/review/requests",
        params={"status": "draft", "candidate_search": "review-request-owner"},
        headers=jwt_headers(reviewer_token),
    )
    assert listing.status_code == 200, listing.text
    assert [item["id"] for item in listing.json()] == [request_id]
    assert listing.json()[0]["candidate_user_id"] == owner["user_id"]

    detail = client.get(
        f"/api/equivalences/review/requests/{request_id}",
        headers=jwt_headers(reviewer_token),
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["documents"] == []
    assert detail.json()["courses"] == []
    assert detail.json()["reports"] == []


@pytest.mark.parametrize("role", ["candidate", "admin"])
def test_liste_et_detail_review_refusent_candidate_et_admin(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    role,
):
    client = epic23_app(fake_redis)
    registration = register_candidate(client, f"review-denied-{role}@example.com")
    set_user_role(sqlite_sessions, registration["user_id"], role)
    token = login_candidate(
        client,
        f"review-denied-{role}@example.com",
    )["access_token"]

    listing = client.get(
        "/api/equivalences/review/requests",
        headers=jwt_headers(token),
    )
    detail = client.get(
        "/api/equivalences/review/requests/1",
        headers=jwt_headers(token),
    )
    assert listing.status_code == 403
    assert detail.status_code == 403

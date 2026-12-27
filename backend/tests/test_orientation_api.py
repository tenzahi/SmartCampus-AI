"""Isolated tests for the candidate-facing Orientation API."""

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes.orientation import router as orientation_router
from app.core.dependencies import get_current_user
from app.db.models import Conversation, ConversationProfile, GuestSession, User
from app.db.session import get_db
from app.schemas.orientation import OrientationRequest


PASSWORD = "Secure-test-password-23"
RECOMMENDATIONS_URL = "/api/orientation/recommendations"
CHAT_PROFILE_URL = "/api/orientation/chat-profile"
PROFILE_URL = "/api/orientation/profile"


@pytest.fixture
def orientation_client(epic23_app, fake_redis, sqlite_sessions):
    return epic23_app(fake_redis, sqlite_sessions)


def _register_and_login(client, email: str) -> tuple[dict, int]:
    registered = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": PASSWORD,
            "full_name": "Orientation API Candidate",
        },
    )
    assert registered.status_code == 201, registered.text
    user_id = registered.json()["user_id"]
    login = client.post(
        "/api/auth/login",
        data={"username": email, "password": PASSWORD},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user_id


def _create_catalogue_tables(db) -> None:
    """Create the SQL-only catalogue tables queried by orientation_service."""
    statements = (
        """
        CREATE TABLE programmes (
            id INTEGER PRIMARY KEY,
            etablissement TEXT NOT NULL,
            nom TEXT NOT NULL,
            niveau TEXT NOT NULL,
            description TEXT
        )
        """,
        """
        CREATE TABLE specialites (
            id INTEGER PRIMARY KEY,
            programme_id INTEGER NOT NULL,
            nom TEXT NOT NULL,
            description TEXT,
            actif BOOLEAN NOT NULL
        )
        """,
        """
        CREATE TABLE programmes_pedagogiques (
            id INTEGER PRIMARY KEY,
            programme_id INTEGER NOT NULL,
            nom TEXT NOT NULL,
            description TEXT,
            actif BOOLEAN NOT NULL
        )
        """,
        """
        CREATE TABLE conditions_admission (
            id INTEGER PRIMARY KEY,
            programme_id INTEGER,
            type_condition TEXT NOT NULL,
            description TEXT NOT NULL,
            valeur TEXT,
            obligatoire BOOLEAN NOT NULL,
            actif BOOLEAN NOT NULL,
            statut_publication TEXT NOT NULL,
            date_debut_validite DATE,
            date_fin_validite DATE
        )
        """,
    )
    for statement in statements:
        db.execute(text(statement))


def _seed_matching_catalogue(db) -> None:
    _create_catalogue_tables(db)
    db.execute(
        text(
            "INSERT INTO programmes "
            "(id, etablissement, nom, niveau, description) VALUES "
            "(1, 'IIT', 'Data Analytics', 'Licence', 'Analytics reporting'), "
            "(2, 'IIT', 'Data Networks', 'Licence', 'Network infrastructure'), "
            "(3, 'IIT', 'Architecture', 'Licence', 'Building design')"
        )
    )
    db.execute(
        text(
            "INSERT INTO specialites "
            "(id, programme_id, nom, description, actif) VALUES "
            "(1, 1, 'Finance', 'Financial analysis', TRUE), "
            "(2, 3, 'Finance', 'Inactive specialty', FALSE)"
        )
    )
    db.execute(
        text(
            "INSERT INTO programmes_pedagogiques "
            "(id, programme_id, nom, description, actif) VALUES "
            "(1, 1, 'Python', 'Data programming', TRUE), "
            "(2, 3, 'Python', 'Inactive programme', FALSE)"
        )
    )
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    db.execute(
        text(
            "INSERT INTO conditions_admission "
            "(id, programme_id, type_condition, description, valeur, obligatoire, "
            "actif, statut_publication, date_debut_validite, date_fin_validite) "
            "VALUES "
            "(1, 1, 'prerequis', 'Diplôme requis', 'Baccalauréat scientifique', "
            "TRUE, TRUE, 'publie', NULL, NULL), "
            "(2, 3, 'prerequis', 'Brouillon', 'Baccalauréat scientifique', "
            "TRUE, TRUE, 'brouillon', NULL, NULL), "
            "(3, 3, 'prerequis', 'Expirée', 'Baccalauréat scientifique', "
            "TRUE, TRUE, 'publie', NULL, :yesterday)"
        ),
        {"yesterday": yesterday},
    )
    db.commit()


def _seed_chat_profile(
    db,
    *,
    claimed_by: int | None,
    status: str,
    profile_json,
    updated_at: datetime,
    include_profile: bool = True,
) -> str:
    session_id = uuid4()
    conversation_id = uuid4()
    now = datetime.now(timezone.utc)
    guest_session = GuestSession(
        id=session_id,
        guest_token_hash="a" * 64,
        expires_at=now + timedelta(days=1),
        last_activity_at=now,
        status=status,
        claimed_by=claimed_by,
        claimed_at=now if status == "claimed" else None,
    )
    db.add(guest_session)
    db.flush()
    db.add(
        Conversation(
            id=conversation_id,
            guest_session_id=session_id,
            candidate_id=claimed_by,
            title="Orientation profile",
            created_at=updated_at,
            updated_at=updated_at,
        )
    )
    if include_profile:
        db.add(
            ConversationProfile(
                conversation_id=conversation_id,
                profile_json=profile_json,
            )
        )
    db.flush()
    return str(conversation_id)


def test_orientation_endpoints_require_authentication(orientation_client):
    assert orientation_client.get(CHAT_PROFILE_URL).status_code == 401
    assert orientation_client.post(
        RECOMMENDATIONS_URL,
        json={"domaine_souhaite": "data"},
    ).status_code == 401

    invalid_headers = {"Authorization": "Bearer invalid.token.value"}
    assert orientation_client.get(
        CHAT_PROFILE_URL,
        headers=invalid_headers,
    ).status_code == 401
    assert orientation_client.post(
        RECOMMENDATIONS_URL,
        headers=invalid_headers,
        json={"domaine_souhaite": "data"},
    ).status_code == 401
    assert orientation_client.get(PROFILE_URL).status_code == 401
    assert orientation_client.put(PROFILE_URL, json={}).status_code == 401


def test_candidate_orientation_profile_is_persisted_and_isolated(orientation_client):
    candidate_a_headers, _ = _register_and_login(
        orientation_client, "orientation-saved-profile-a@example.com"
    )
    candidate_b_headers, _ = _register_and_login(
        orientation_client, "orientation-saved-profile-b@example.com"
    )
    payload = {
        "diplome": "Baccalauréat Mathématiques",
        "specialite": "Informatique",
        "niveau_etudes": "Bac+2",
        "etablissement_origine": "Lycée test",
        "competences": "Python",
        "objectifs_academiques": "Étudier les données",
        "objectifs_professionnels": "Devenir ingénieure",
        "domaine_souhaite": "Data",
    }

    saved = orientation_client.put(PROFILE_URL, headers=candidate_a_headers, json=payload)
    assert saved.status_code == 200, saved.text
    assert saved.json() == payload
    assert orientation_client.get(PROFILE_URL, headers=candidate_a_headers).json() == payload
    assert orientation_client.get(PROFILE_URL, headers=candidate_b_headers).json() == {
        key: None for key in payload
    }


@pytest.mark.parametrize("role", ["admin", "responsable_nau"])
def test_staff_roles_are_forbidden_from_candidate_orientation_endpoints(
    orientation_client, sqlite_sessions, role
):
    headers, user_id = _register_and_login(
        orientation_client, f"orientation-{role}@example.com"
    )
    with sqlite_sessions() as db:
        user = db.get(User, user_id)
        assert user is not None
        user.role = role
        db.commit()

    assert orientation_client.get(CHAT_PROFILE_URL, headers=headers).status_code == 403
    assert orientation_client.post(
        RECOMMENDATIONS_URL,
        headers=headers,
        json={"domaine_souhaite": "data"},
    ).status_code == 403


def test_recommendation_request_normalizes_optional_fields_and_ignores_extra_keys():
    request = OrientationRequest.model_validate(
        {
            "domaine_souhaite": "  data analytics  ",
            "specialite": None,
            "unsupported_parameter": "ignored by the declared schema",
        }
    )

    assert request.domaine_souhaite == "data analytics"
    assert request.specialite is None
    assert not hasattr(request, "unsupported_parameter")


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({}, id="no-signals"),
        pytest.param({"domaine_souhaite": ""}, id="empty-string"),
        pytest.param({"domaine_souhaite": "   "}, id="whitespace-only"),
        pytest.param({"etablissement_origine": "Tunisie"}, id="origin-is-not-a-signal"),
        pytest.param({"domaine_souhaite": 42}, id="wrong-json-type"),
    ],
)
def test_recommendation_endpoint_rejects_invalid_or_signal_free_payloads(
    orientation_client, payload
):
    headers, _ = _register_and_login(
        orientation_client, "orientation-invalid-input@example.com"
    )
    response = orientation_client.post(
        RECOMMENDATIONS_URL,
        headers=headers,
        json=payload,
    )

    assert response.status_code == 422


def test_recommendation_endpoint_normalizes_whitespace_in_request_fields(
    orientation_client, sqlite_sessions
):
    headers, _ = _register_and_login(
        orientation_client, "orientation-http-normalization@example.com"
    )
    with sqlite_sessions() as db:
        _create_catalogue_tables(db)
        db.execute(
            text(
                "INSERT INTO programmes "
                "(id, etablissement, nom, niveau, description) VALUES "
                "(1, 'IIT', 'Data Analytics', 'Licence', 'Analytics reporting')"
            )
        )
        db.commit()

    response = orientation_client.post(
        RECOMMENDATIONS_URL,
        headers=headers,
        json={
            "diplome": "   ",
            "domaine_souhaite": "  Data  ",
            "objectifs_academiques": "  analytics  ",
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["formation_id"] for item in body["recommendations"]] == [1]
    assert body["recommendations"][0]["matched_terms"] == ["analytics", "data"]
    assert any("diplôme" in question.lower() for question in body["follow_up_questions"])
    assert any("diplôme n'est pas renseigné" in gap.lower() for gap in body["recommendations"][0]["gaps"])


def test_recommendation_request_enforces_declared_maximum_lengths():
    valid = OrientationRequest.model_validate(
        {"diplome": "d" * 300, "competences": "c" * 1000}
    )
    assert len(valid.diplome) == 300
    assert len(valid.competences) == 1000

    with pytest.raises(ValidationError):
        OrientationRequest.model_validate({"diplome": "d" * 301})
    with pytest.raises(ValidationError):
        OrientationRequest.model_validate({"competences": "c" * 1001})


def test_candidate_recommendations_use_catalogue_and_return_declared_fields(
    orientation_client, sqlite_sessions
):
    headers, _ = _register_and_login(
        orientation_client, "orientation-recommendations@example.com"
    )
    with sqlite_sessions() as db:
        _seed_matching_catalogue(db)

    response = orientation_client.post(
        RECOMMENDATIONS_URL,
        headers=headers,
        json={
            "diplome": "Baccalauréat scientifique",
            "specialite": "Finance",
            "niveau_etudes": "Licence",
            "etablissement_origine": "Lycée de test",
            "competences": "Python",
            "objectifs_academiques": "analytics",
            "domaine_souhaite": "Data",
            "private_candidate_note": "must not be returned",
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"recommendations", "follow_up_questions", "message", "method"}
    assert body["method"] == "correspondance_catalogue"
    assert body["message"] is None
    assert [item["formation_id"] for item in body["recommendations"]] == [1, 2]

    best = body["recommendations"][0]
    assert set(best) == {
        "formation_id",
        "nom",
        "etablissement",
        "niveau",
        "description",
        "score",
        "reasons",
        "matched_terms",
        "prerequisites",
        "gaps",
    }
    assert best["nom"] == "Data Analytics"
    assert best["score"] is None
    assert best["matched_terms"] == [
        "analytics",
        "baccalaureat",
        "data",
        "finance",
        "python",
        "scientifique",
    ]
    assert len(best["reasons"]) == 5
    assert best["prerequisites"] == [
        {
            "type_condition": "prerequis",
            "description": "Diplôme requis",
            "valeur": "Baccalauréat scientifique",
            "obligatoire": True,
        }
    ]
    assert best["gaps"] == []
    assert body["recommendations"][1]["reasons"] == [
        "Le domaine souhaité correspond au contenu de la formation (data)."
    ]
    assert "private_candidate_note" not in response.text
    assert "must not be returned" not in response.text


def test_equal_recommendation_scores_are_ordered_by_formation_name(
    orientation_client, sqlite_sessions
):
    headers, _ = _register_and_login(
        orientation_client, "orientation-ordering@example.com"
    )
    with sqlite_sessions() as db:
        _create_catalogue_tables(db)
        db.execute(
            text(
                "INSERT INTO programmes "
                "(id, etablissement, nom, niveau, description) VALUES "
                "(1, 'IIT', 'Data Zeta', 'Licence', NULL), "
                "(2, 'IIT', 'Data Alpha', 'Licence', NULL)"
            )
        )
        db.commit()

    response = orientation_client.post(
        RECOMMENDATIONS_URL,
        headers=headers,
        json={"domaine_souhaite": "data"},
    )

    assert response.status_code == 200, response.text
    assert [item["nom"] for item in response.json()["recommendations"]] == [
        "Data Alpha",
        "Data Zeta",
    ]


def test_empty_catalogue_returns_empty_recommendations_and_follow_up_questions(
    orientation_client, sqlite_sessions
):
    headers, _ = _register_and_login(
        orientation_client, "orientation-empty-catalogue@example.com"
    )
    with sqlite_sessions() as db:
        _create_catalogue_tables(db)

    response = orientation_client.post(
        RECOMMENDATIONS_URL,
        headers=headers,
        json={"domaine_souhaite": "astronomy"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["recommendations"] == []
    assert "Aucune formation" in response.json()["message"]
    assert len(response.json()["follow_up_questions"]) == 4


def test_non_empty_catalogue_without_matches_returns_follow_up_questions(
    orientation_client, sqlite_sessions
):
    headers, _ = _register_and_login(
        orientation_client, "orientation-nonmatching-catalogue@example.com"
    )
    with sqlite_sessions() as db:
        _create_catalogue_tables(db)
        db.execute(
            text(
                "INSERT INTO programmes "
                "(id, etablissement, nom, niveau, description) VALUES "
                "(41, 'IIT', 'Marine Biology', 'Licence', 'Ocean ecosystems')"
            )
        )
        db.commit()

    response = orientation_client.post(
        RECOMMENDATIONS_URL,
        headers=headers,
        json={"domaine_souhaite": "astronomy"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["recommendations"] == []
    assert body["message"] is not None
    assert body["follow_up_questions"] == [
        "Quel diplôme avez-vous obtenu ou préparez-vous actuellement ?",
        "Quel est votre niveau d'études actuel ?",
        "Quels sont vos objectifs académiques ou professionnels ?",
        "Quelles compétences ou expériences pertinentes pouvez-vous mentionner ?",
    ]


@pytest.mark.parametrize(
    "diplome, expected_missing_diploma_gap",
    [
        pytest.param(None, True, id="diploma-missing"),
        pytest.param("Licence en arts visuels", False, id="no-lexical-overlap"),
    ],
)
def test_recommendation_gaps_report_missing_or_mismatched_required_background(
    orientation_client, sqlite_sessions, diplome, expected_missing_diploma_gap
):
    headers, _ = _register_and_login(
        orientation_client,
        f"orientation-gap-{expected_missing_diploma_gap}@example.com",
    )
    with sqlite_sessions() as db:
        _create_catalogue_tables(db)
        db.execute(
            text(
                "INSERT INTO programmes "
                "(id, etablissement, nom, niveau, description) VALUES "
                "(51, 'IIT', 'Data Analytics', 'Licence', 'Analytics reporting')"
            )
        )
        db.execute(
            text(
                "INSERT INTO conditions_admission "
                "(id, programme_id, type_condition, description, valeur, obligatoire, "
                "actif, statut_publication, date_debut_validite, date_fin_validite) "
                "VALUES (1, 51, 'prerequis', 'Diplôme requis', "
                "'Baccalauréat scientifique', TRUE, TRUE, 'publie', NULL, NULL)"
            )
        )
        db.commit()

    payload = {"domaine_souhaite": "data"}
    if diplome is not None:
        payload["diplome"] = diplome
    response = orientation_client.post(
        RECOMMENDATIONS_URL,
        headers=headers,
        json=payload,
    )

    assert response.status_code == 200, response.text
    recommendation = response.json()["recommendations"][0]
    assert any(
        "à vérifier auprès de l'établissement" in gap.lower()
        and "diplôme requis" in gap.lower()
        for gap in recommendation["gaps"]
    )
    assert any("diplôme requis" in item["description"].lower() for item in recommendation["prerequisites"])
    assert any(
        "diplôme n'est pas renseigné" in gap.lower()
        for gap in recommendation["gaps"]
    ) is expected_missing_diploma_gap


def test_chat_profile_uses_latest_claimed_profile_owned_by_current_candidate(
    orientation_client, sqlite_sessions
):
    candidate_a_headers, candidate_a_id = _register_and_login(
        orientation_client, "orientation-profile-a@example.com"
    )
    candidate_b_headers, candidate_b_id = _register_and_login(
        orientation_client, "orientation-profile-b@example.com"
    )
    old_time = datetime(2025, 1, 1, tzinfo=timezone.utc)
    latest_time = datetime(2025, 2, 1, tzinfo=timezone.utc)
    foreign_time = datetime(2025, 3, 1, tzinfo=timezone.utc)
    active_time = datetime(2025, 4, 1, tzinfo=timezone.utc)

    with sqlite_sessions() as db:
        _seed_chat_profile(
            db,
            claimed_by=candidate_a_id,
            status="claimed",
            profile_json={"bac_section": "Économie et gestion", "interets": ["business"]},
            updated_at=old_time,
        )
        latest_a = _seed_chat_profile(
            db,
            claimed_by=candidate_a_id,
            status="claimed",
            profile_json={
                "bac_section": "Mathématiques",
                "interets": ["robotique", "données"],
                "moyenne": 16.5,
                "private_note": "must not be returned",
            },
            updated_at=latest_time,
        )
        latest_b = _seed_chat_profile(
            db,
            claimed_by=candidate_b_id,
            status="claimed",
            profile_json={"bac_section": "Lettres", "interets": ["gestion"]},
            updated_at=foreign_time,
        )
        _seed_chat_profile(
            db,
            claimed_by=None,
            status="active",
            profile_json={"bac_section": "Guest-only"},
            updated_at=active_time,
        )
        db.commit()

    a_response = orientation_client.get(CHAT_PROFILE_URL, headers=candidate_a_headers)
    b_response = orientation_client.get(CHAT_PROFILE_URL, headers=candidate_b_headers)

    assert a_response.status_code == 200, a_response.text
    assert a_response.json() == {
        "available": True,
        "diplome": "Baccalauréat Mathématiques",
        "domaine_souhaite": "robotique, données",
        "moyenne": 16.5,
        "source_conversation_id": latest_a,
    }
    assert "private_note" not in a_response.text
    assert "Guest-only" not in a_response.text
    assert "Lettres" not in a_response.text

    assert b_response.status_code == 200, b_response.text
    assert b_response.json()["diplome"] == "Baccalauréat Lettres"
    assert b_response.json()["source_conversation_id"] == latest_b
    assert "Mathématiques" not in b_response.text


@pytest.mark.parametrize(
    "profile_json, include_profile",
    [
        pytest.param({}, False, id="missing-profile-row"),
        pytest.param([], True, id="non-object-profile"),
        pytest.param({"unrelated": "value"}, True, id="no-supported-fields"),
    ],
)
def test_chat_profile_reports_unavailable_without_supported_profile_data(
    orientation_client, sqlite_sessions, profile_json, include_profile
):
    headers, candidate_id = _register_and_login(
        orientation_client, f"orientation-no-profile-{include_profile}@example.com"
    )
    with sqlite_sessions() as db:
        _seed_chat_profile(
            db,
            claimed_by=candidate_id,
            status="claimed",
            profile_json=profile_json,
            updated_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
            include_profile=include_profile,
        )
        db.commit()

    response = orientation_client.get(CHAT_PROFILE_URL, headers=headers)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "available": False,
        "diplome": None,
        "domaine_souhaite": None,
        "moyenne": None,
        "source_conversation_id": None,
    }


def test_chat_profile_with_only_average_is_available(
    orientation_client, sqlite_sessions
):
    headers, candidate_id = _register_and_login(
        orientation_client, "orientation-profile-average-only@example.com"
    )
    with sqlite_sessions() as db:
        source_conversation_id = _seed_chat_profile(
            db,
            claimed_by=candidate_id,
            status="claimed",
            profile_json={"moyenne": 14.25},
            updated_at=datetime(2025, 5, 1, tzinfo=timezone.utc),
        )
        db.commit()

    response = orientation_client.get(CHAT_PROFILE_URL, headers=headers)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "available": True,
        "diplome": None,
        "domaine_souhaite": None,
        "moyenne": 14.25,
        "source_conversation_id": source_conversation_id,
    }


def test_database_failure_returns_generic_server_error_without_details():
    class BrokenDatabase:
        def execute(self, *args, **kwargs):
            raise SQLAlchemyError("PRIVATE catalogue connection detail")

    app = FastAPI()
    app.include_router(orientation_router)
    app.dependency_overrides[get_db] = lambda: BrokenDatabase()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=101,
        role="candidate",
    )

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(
            RECOMMENDATIONS_URL,
            json={"domaine_souhaite": "data"},
        )

    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert "PRIVATE catalogue connection detail" not in response.text

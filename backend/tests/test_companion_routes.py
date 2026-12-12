import uuid

from redis.exceptions import RedisError
from sqlalchemy import text

from app.db.models import Conversation, Message, User
from app.services import llm_client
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


def test_companion_chat_lifecycle_and_confirmation(
    epic23_app, fake_redis, sqlite_sessions, monkeypatch
):
    monkeypatch.setattr(
        llm_client,
        "generate_answer",
        lambda history, profile=None: "Question suivante",
    )
    _seed_programme(sqlite_sessions, 1)
    client = epic23_app(fake_redis)

    register_candidate(client, "comp-route@example.com")
    token = login_candidate(client, "comp-route@example.com")["access_token"]

    r1 = client.post(
        "/api/companion/chat",
        headers=jwt_headers(token),
        json={
            "message": "Bonjour",
            "programme_id": 1,
            "academic_year": "2026-2027",
        },
    )
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["state"] == "collecting"
    assert b1["confirmation_token"] is None
    conv_id = b1["conversation_id"]
    assert client.get(
        "/api/conversations",
        headers=jwt_headers(token),
    ).json()[0]["title"] == "Bonjour"

    r2 = client.post(
        "/api/companion/chat",
        headers=jwt_headers(token),
        json={
            "conversation_id": conv_id,
            "updates": {
                "phone": "+21620000000",
                "nationality": "Tunisienne",
                "education_level": "Licence",
                "origin_institution": "FST",
            },
        },
    )
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["state"] == "awaiting_confirmation"
    assert b2["confirmation_token"] is not None

    # Confirmation sans token valide -> 409
    bad_confirm = client.post(
        "/api/companion/chat",
        headers=jwt_headers(token),
        json={
            "conversation_id": conv_id,
            "confirm": True,
            "confirmation_token": "invalid-token",
        },
    )
    assert bad_confirm.status_code == 409

    # Confirmation valide -> 200, submitted
    ok_confirm = client.post(
        "/api/companion/chat",
        headers=jwt_headers(token),
        json={
            "conversation_id": conv_id,
            "confirm": True,
            "confirmation_token": b2["confirmation_token"],
        },
    )
    assert ok_confirm.status_code == 200, ok_confirm.text
    assert ok_confirm.json()["state"] == "submitted"
    assert ok_confirm.json()["preinscription_id"] is not None

    history = client.get(
        f"/api/conversations/{conv_id}",
        headers=jwt_headers(token),
    )
    assert history.status_code == 200, history.text
    assert [message["role"] for message in history.json()["messages"]] == [
        "user",
        "assistant",
        "assistant",
        "assistant",
    ]
    resumed = client.get(
        "/api/companion/conversations/latest",
        headers=jwt_headers(token),
    )
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["conversation_id"] == conv_id
    assert resumed.json()["state"] == "submitted"
    assert [message["role"] for message in resumed.json()["messages"]] == [
        "user",
        "assistant",
        "assistant",
        "assistant",
    ]


def test_companion_chat_auth_rbac_isolation_and_validation(
    epic23_app, fake_redis, sqlite_sessions
):
    _seed_programme(sqlite_sessions, 1)
    client = epic23_app(fake_redis)

    # 401 sans JWT
    assert client.post("/api/companion/chat", json={"message": "Salut"}).status_code == 401

    # 403 pour un rôle non autorisé
    rev = register_candidate(client, "comp-rev@example.com")
    set_user_role(sqlite_sessions, rev["user_id"], "responsable_nau")
    rev_token = login_candidate(client, "comp-rev@example.com")["access_token"]
    assert (
        client.post(
            "/api/companion/chat",
            headers=jwt_headers(rev_token),
            json={"message": "Salut"},
        ).status_code
        == 403
    )

    register_candidate(client, "comp-o1@example.com")
    o1_token = login_candidate(client, "comp-o1@example.com")["access_token"]
    register_candidate(client, "comp-o2@example.com")
    o2_token = login_candidate(client, "comp-o2@example.com")["access_token"]

    # 422 pour champ extra interdit (ex: user_id arbitraire)
    assert (
        client.post(
            "/api/companion/chat",
            headers=jwt_headers(o1_token),
            json={"user_id": 999, "message": "Test"},
        ).status_code
        == 422
    )

    # 404 isolation entre candidats
    c1 = client.post(
        "/api/companion/chat",
        headers=jwt_headers(o1_token),
        json={"programme_id": 1, "academic_year": "2026-2027"},
    )
    assert c1.status_code == 200
    conv_id = c1.json()["conversation_id"]
    assert (
        client.get(
            "/api/companion/conversations/latest",
            headers=jwt_headers(o2_token),
        ).json()
        is None
    )

    assert (
        client.post(
            "/api/companion/chat",
            headers=jwt_headers(o2_token),
            json={"conversation_id": conv_id, "message": "Accès interdit"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/conversations/{conv_id}",
            headers=jwt_headers(o2_token),
        ).status_code
        == 404
    )


def test_legacy_conversation_title_is_computed_without_database_write(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis)
    registered = register_candidate(client, "legacy-conversation@example.com")
    token = login_candidate(client, "legacy-conversation@example.com")["access_token"]

    with sqlite_sessions() as db:
        candidate = db.get(User, registered["user_id"])
        assert candidate is not None
        conversation = Conversation(candidate_id=candidate.id)
        db.add(conversation)
        db.flush()
        db.add(
            Message(
                conversation_id=conversation.id,
                role="user",
                content="  Reprendre ma préinscription  ",
            )
        )
        db.commit()
        conversation_id = str(conversation.id)

    listed = client.get("/api/conversations", headers=jwt_headers(token))
    assert listed.status_code == 200
    assert listed.json()[0]["title"] == "Reprendre ma préinscription"

    detail = client.get(
        f"/api/conversations/{conversation_id}",
        headers=jwt_headers(token),
    )
    assert detail.status_code == 200
    assert detail.json()["title"] == "Reprendre ma préinscription"

    with sqlite_sessions() as db:
        conversation = db.get(Conversation, uuid.UUID(conversation_id))
        assert conversation is not None
        assert conversation.title is None


def test_companion_chat_redis_outage_fails_closed_without_leak(epic23_app):
    class BrokenRedis:
        def get(self, key: str):
            raise RedisError("Redis down")

    client = epic23_app(BrokenRedis())
    register_candidate(client, "comp-redis@example.com")
    token = login_candidate(client, "comp-redis@example.com")["access_token"]

    res = client.post(
        "/api/companion/chat",
        headers=jwt_headers(token),
        json={"message": "Bonjour"},
    )
    assert res.status_code == 503
    assert "Redis down" not in res.text

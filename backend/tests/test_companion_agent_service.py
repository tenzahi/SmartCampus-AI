import pytest
from sqlalchemy import text

from app.core.exceptions import SmartCampusException
from app.db.models import Message, Preinscription, User
from app.schemas.companion_agent import CompanionChatRequest
from app.services import llm_client
from app.services.companion_agent_service import CompanionAgentService
from epic23_test_support import MemoryRedis


def _seed_programme(db, programme_id: int = 1) -> None:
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


def _create_user(db, email: str, full_name: str = "Amira BenAli") -> User:
    user = User(
        email=email,
        password_hash="hashed",
        full_name=full_name,
        role="candidate",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _complete_updates() -> dict:
    return {
        "phone": "+21620000000",
        "nationality": "Tunisienne",
        "education_level": "Licence",
        "origin_institution": "FST",
    }


def test_collecte_progressive_et_champs_manquants(sqlite_sessions, monkeypatch):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        _seed_programme(db, 1)
        user = _create_user(db, "comp-prog@example.com")

        r1 = CompanionAgentService.handle_turn(
            db,
            redis,
            user,
            CompanionChatRequest(
                message="Bonjour, mon bac info avec 15.5 de moyenne",
                programme_id=1,
                academic_year="2026-2027",
            ),
        )
        assert r1.state == "collecting"
        assert "phone" in r1.missing_fields
        assert r1.confirmation_token is None
        assert r1.collected_data["first_name"] == "Amira"
        assert r1.collected_data["last_name"] == "BenAli"
        assert r1.collected_data["email"] == "comp-prog@example.com"
        assert r1.programme_name == "Cycle Ingénieur Informatique"
        messages = (
            db.query(Message)
            .filter(Message.conversation_id == r1.conversation_id)
            .order_by(Message.id.asc())
            .all()
        )
        assert [(message.role, message.content) for message in messages] == [
            ("user", "Bonjour, mon bac info avec 15.5 de moyenne"),
            ("assistant", "Quel est votre numéro de téléphone ?"),
        ]


def test_recapitulatif_confirmation_invalide_correction_et_soumission(
    sqlite_sessions, monkeypatch
):
    monkeypatch.setattr(
        llm_client,
        "generate_answer",
        lambda history, profile: "Réponse LLM",
    )
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        _seed_programme(db, 1)
        user = _create_user(db, "comp-flow@example.com")

        r1 = CompanionAgentService.handle_turn(
            db,
            redis,
            user,
            CompanionChatRequest(
                programme_id=1,
                academic_year="2026-2027",
                updates=_complete_updates(),
            ),
        )
        assert r1.state == "awaiting_confirmation"
        assert r1.missing_fields == []
        assert r1.summary is not None
        assert r1.confirmation_token is not None
        old_token = r1.confirmation_token

        # Confirmation absente -> reste awaiting_confirmation sans soumettre
        r_no_confirm = CompanionAgentService.handle_turn(
            db,
            redis,
            user,
            CompanionChatRequest(conversation_id=r1.conversation_id, confirm=False),
        )
        assert r_no_confirm.preinscription_id is None

        # Token invalide -> 409
        with pytest.raises(SmartCampusException) as exc_bad:
            CompanionAgentService.handle_turn(
                db,
                redis,
                user,
                CompanionChatRequest(
                    conversation_id=r1.conversation_id,
                    confirm=True,
                    confirmation_token="mauvais-token",
                ),
            )
        assert exc_bad.value.status_code == 409

        # Correction après récapitulatif -> invalide l'ancien token
        r_corr = CompanionAgentService.handle_turn(
            db,
            redis,
            user,
            CompanionChatRequest(
                conversation_id=r1.conversation_id,
                updates={"origin_institution": "INSAT"},
            ),
        )
        assert r_corr.state == "awaiting_confirmation"
        assert r_corr.confirmation_token is not None
        assert r_corr.confirmation_token != old_token

        # Ancien token refusé -> 409
        with pytest.raises(SmartCampusException) as exc_old:
            CompanionAgentService.handle_turn(
                db,
                redis,
                user,
                CompanionChatRequest(
                    conversation_id=r1.conversation_id,
                    confirm=True,
                    confirmation_token=old_token,
                ),
            )
        assert exc_old.value.status_code == 409

        # Confirmation valide -> soumission SA-74
        r_sub = CompanionAgentService.handle_turn(
            db,
            redis,
            user,
            CompanionChatRequest(
                conversation_id=r1.conversation_id,
                confirm=True,
                confirmation_token=r_corr.confirmation_token,
            ),
        )
        assert r_sub.state == "submitted"
        assert r_sub.preinscription_id is not None
        pre = db.get(Preinscription, r_sub.preinscription_id)
        assert pre is not None
        assert pre.status == "submitted"
        assert pre.origin_institution == "INSAT"
        assistant_messages = (
            db.query(Message)
            .filter(
                Message.conversation_id == r1.conversation_id,
                Message.role == "assistant",
            )
            .all()
        )
        assert len(assistant_messages) == 4

        # Prévention double soumission sur la même conversation -> 409
        with pytest.raises(SmartCampusException) as exc_dup:
            CompanionAgentService.handle_turn(
                db,
                redis,
                user,
                CompanionChatRequest(
                    conversation_id=r1.conversation_id,
                    confirm=True,
                    confirmation_token=r_corr.confirmation_token,
                ),
            )
        assert exc_dup.value.status_code == 409


def test_ollama_indisponible_bascule_en_mode_deterministe(sqlite_sessions, monkeypatch):
    def _raise_unavailable(history, profile=None):
        raise llm_client.LLMUnavailableError("Ollama down")

    monkeypatch.setattr(llm_client, "generate_answer", _raise_unavailable)
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        _seed_programme(db, 1)
        user = _create_user(db, "comp-nollm@example.com")

        res = CompanionAgentService.handle_turn(
            db,
            redis,
            user,
            CompanionChatRequest(
                message="Bonjour",
                programme_id=1,
                academic_year="2026-2027",
            ),
        )
        assert res.state == "collecting"
        assert "phone" in res.reply


def test_isolation_entre_conversations_utilisateurs(sqlite_sessions):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        _seed_programme(db, 1)
        user1 = _create_user(db, "comp-u1@example.com")
        user2 = _create_user(db, "comp-u2@example.com")

        r1 = CompanionAgentService.handle_turn(
            db,
            redis,
            user1,
            CompanionChatRequest(programme_id=1, academic_year="2026-2027"),
        )
        with pytest.raises(SmartCampusException) as exc:
            CompanionAgentService.handle_turn(
                db,
                redis,
                user2,
                CompanionChatRequest(conversation_id=r1.conversation_id),
            )
        assert exc.value.status_code == 404

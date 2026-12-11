from sqlalchemy import text

from app.db.models import Preinscription, User
from app.schemas.companion_agent import CompanionChatRequest
from app.services.companion_agent_service import CompanionAgentService
from epic23_test_support import MemoryRedis


def _setup_programmes(db, rows: list[tuple[int, str, str, str]]) -> None:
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
    for pid, etab, nom, niveau in rows:
        db.execute(
            text(
                """
                INSERT INTO programmes (id, etablissement, nom, niveau, description)
                VALUES (:id, :etab, :nom, :niveau, 'Formation')
                """
            ),
            {"id": pid, "etab": etab, "nom": nom, "niveau": niveau},
        )
    db.commit()


def _create_candidate(db, email: str) -> User:
    user = User(
        email=email,
        password_hash="x",
        full_name="",
        role="candidate",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_extract_all_fields_from_natural_message(sqlite_sessions):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        _setup_programmes(
            db,
            [(1, "IIT", "Génie Informatique", "Ingénieur")],
        )
        user = _create_candidate(db, "ahmed@example.com")

        res = CompanionAgentService.handle_turn(
            db,
            redis,
            user,
            CompanionChatRequest(
                message=(
                    "Je souhaite intégrer la formation Génie Informatique pour l'année universitaire 2026-2027. "
                    "Je m'appelle Ahmed Ben Ali, mon téléphone est 20123456, je suis de nationalité tunisienne, "
                    "j'ai une licence en informatique et j'ai étudié à l'Institut International de Technologie de Sfax."
                )
            ),
        )

        assert res.collected_data["programme_id"] == 1
        assert res.collected_data["academic_year"] == "2026-2027"
        assert res.collected_data["first_name"] == "Ahmed"
        assert res.collected_data["last_name"] == "Ben Ali"
        assert res.collected_data["phone"] == "20123456"
        assert res.collected_data["nationality"] == "tunisienne"
        assert "licence" in res.collected_data["education_level"].lower()
        assert "Institut International de Technologie de Sfax" in res.collected_data["origin_institution"]
        assert res.missing_fields == []
        assert res.state == "awaiting_confirmation"
        assert res.summary is not None
        assert res.summary["programme_id"] == 1
        assert res.summary["programme_name"] == "Génie Informatique"
        assert db.query(Preinscription).count() == 0


def test_unknown_and_ambiguous_programme_resolution(sqlite_sessions):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        _setup_programmes(
            db,
            [
                (1, "IIT", "Génie Informatique", "Ingénieur"),
                (2, "IIT", "Génie Industriel", "Ingénieur"),
            ],
        )
        user = _create_candidate(db, "ambig@example.com")

        # Formation inconnue -> programme_id reste absent
        r_unknown = CompanionAgentService.handle_turn(
            db,
            redis,
            user,
            CompanionChatRequest(message="Je veux intégrer la formation Philosophie"),
        )
        assert "programme_id" not in r_unknown.collected_data
        assert "programme_id" in r_unknown.missing_fields

        # Plusieurs formations similaires ("Génie") -> demande de choix
        r_ambig = CompanionAgentService.handle_turn(
            db,
            redis,
            user,
            CompanionChatRequest(
                conversation_id=r_unknown.conversation_id,
                message="Je souhaite intégrer une formation Génie",
            ),
        )
        assert "programme_id" not in r_ambig.collected_data
        assert len(r_ambig.programme_candidates) == 2


def test_progressive_merge_preserves_existing_data(sqlite_sessions):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        _setup_programmes(db, [(1, "IIT", "Génie Informatique", "Ingénieur")])
        user = _create_candidate(db, "prog@example.com")

        r1 = CompanionAgentService.handle_turn(
            db,
            redis,
            user,
            CompanionChatRequest(
                message="Je m'appelle Ahmed Ben Ali, mon téléphone est 20123456."
            ),
        )
        assert r1.collected_data["first_name"] == "Ahmed"
        assert r1.collected_data["phone"] == "20123456"
        assert "academic_year" in r1.missing_fields

        r2 = CompanionAgentService.handle_turn(
            db,
            redis,
            user,
            CompanionChatRequest(
                conversation_id=r1.conversation_id,
                message="Je veux intégrer la formation Génie Informatique pour 2026-2027.",
            ),
        )
        # Conservation des données précédentes
        assert r2.collected_data["first_name"] == "Ahmed"
        assert r2.collected_data["phone"] == "20123456"
        # Nouvelles données ajoutées
        assert r2.collected_data["programme_id"] == 1
        assert r2.collected_data["academic_year"] == "2026-2027"
        assert "programme_id" not in r2.missing_fields
        assert "academic_year" not in r2.missing_fields
        assert db.query(Preinscription).count() == 0


def test_programme_resolution_strict_and_level_coherent(sqlite_sessions):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        # Fixture SQLite reproduisant la structure du catalogue de démonstration
        _setup_programmes(
            db,
            [
                (1, "IIT", "Licence Informatique (démo)", "Licence"),
                (2, "IIT", "Cycle préparatoire intégré (démo)", "Prépa"),
                (3, "IIT", "Cycle ingénieur (démo)", "Ingénierie"),
                (4, "ISB", "Formation ISB (démo)", "Licence"),
            ],
        )
        user = _create_candidate(db, "strict@example.com")

        # 1. "Génie Informatique" ne sélectionne pas "Licence Informatique (démo)"
        r1 = CompanionAgentService.handle_turn(
            db, redis, user,
            CompanionChatRequest(message="Je souhaite intégrer la formation Génie Informatique."),
        )
        assert "programme_id" not in r1.collected_data
        assert len(r1.programme_candidates) == 4

        # 2. "Cycle ingénieur en Génie Informatique" ne sélectionne pas "Licence Informatique (démo)"
        r2 = CompanionAgentService.handle_turn(
            db, redis, user,
            CompanionChatRequest(message="Je veux faire un Cycle ingénieur en Génie Informatique."),
        )
        assert r2.collected_data.get("programme_id") != 1

        # 3. Correspondance exacte (avec accents et casse différente, hors mention "(démo)")
        r3 = CompanionAgentService.handle_turn(
            db, redis, user,
            CompanionChatRequest(message="Je souhaite intégrer la licence informatique."),
        )
        assert r3.collected_data["programme_id"] == 1

        # 4. Niveau incompatible refusé ("Master" + "Licence Informatique" -> refusé)
        r4 = CompanionAgentService.handle_turn(
            db, redis, user,
            CompanionChatRequest(message="Je veux un master licence informatique."),
        )
        assert "programme_id" not in r4.collected_data

        # 5. Formation inexistante -> programme_id = None
        r5 = CompanionAgentService.handle_turn(
            db, redis, user,
            CompanionChatRequest(message="Je veux intégrer la formation Médecine."),
        )
        assert "programme_id" not in r5.collected_data

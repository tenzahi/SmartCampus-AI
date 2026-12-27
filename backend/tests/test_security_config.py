"""Vérifications statiques de la configuration de sécurité.

Aucun test ici n'ouvre de connexion PostgreSQL : les contrôles de démarrage
sont exécutés dans des sous-processus Python avec ``DATABASE_URL=sqlite://``
(le moteur SQLAlchemy est créé mais jamais connecté).
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.security import (
    MIN_SECRET_KEY_LENGTH,
    validate_secret_key,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATION_FILE = (
    BACKEND_DIR
    / "alembic"
    / "versions"
    / "0b68f51fe976_creation_des_tables_epic23.py"
)

VALID_SECRET = (
    "aZ3kLm9Qp2Rt7Vx4Bc8Nd1Fg6Hj5Ws0Ye3Ur9Iv2Ot8Pq4Lm7Kd1Jf6"
)
AUDIT_MIGRATION_FILE = (
    BACKEND_DIR
    / "alembic"
    / "versions"
    / "c9e6f4a12d30_create_admin_audit_events.py"
)
PREINSCRIPTION_MIGRATION_FILE = (
    BACKEND_DIR
    / "alembic"
    / "versions"
    / "e5b8c3198a42_create_preinscriptions.py"
)
APPOINTMENT_MIGRATION_FILE = (
    BACKEND_DIR
    / "alembic"
    / "versions"
    / "f6c9d4209b53_create_appointments.py"
)
AGENT_TOOLS_MIGRATION_FILE = (
    BACKEND_DIR
    / "alembic"
    / "versions"
    / "c7e2a91d4f30_create_agent_tool_tables.py"
)
SA77_MIGRATION_FILES = (
    BACKEND_DIR
    / "alembic"
    / "versions"
    / "20241201_create_interview_questions_and_evaluation_criteria.py",
    BACKEND_DIR
    / "alembic"
    / "versions"
    / "20241202_create_interview_sessions_and_answers.py",
    BACKEND_DIR
    / "alembic"
    / "versions"
    / "20241203_add_unique_constraint_interview_answers.py",
    BACKEND_DIR
    / "alembic"
    / "versions"
    / "20241204_create_interview_evaluations_and_reports.py",
)
EXPECTED_INTERVIEW_TABLES = {
    "interview_questions",
    "evaluation_criteria",
    "interview_sessions",
    "interview_answers",
    "interview_evaluations",
    "evaluation_criterion_scores",
    "competency_reports",
}

EXPECTED_BASE_TABLES = {
    "users",
    "guest_sessions",
    "conversations",
    "conversation_profiles",
    "messages",
}
EXPECTED_DOCUMENT_TABLES = {"documents", "document_chunks"}
EXPECTED_AGENT_TABLES = {"agent_tool_configs", "agent_tool_calls"} 
EXPECTED_FEEDBACK_TABLES = {
    "message_feedbacks",
    "feedback_analysis_runs",
    "feedback_analysis_items",
}  # SA-67
EXPECTED_TABLES = (
    EXPECTED_BASE_TABLES
    | {
        "admin_audit_events",
        "equivalence_requests",
        "equivalence_documents",
        "extracted_courses",
        "equivalence_reports",
        "equivalence_decisions",
        "preinscriptions",
        "appointment_slots",
        "appointments",
    }
    | EXPECTED_DOCUMENT_TABLES
    | EXPECTED_INTERVIEW_TABLES
    | EXPECTED_AGENT_TABLES
    | EXPECTED_FEEDBACK_TABLES
)


def _run_python(code: str, **overrides: str) -> subprocess.CompletedProcess:
    """Exécuter du code dans un sous-processus avec un environnement isolé."""
    env = os.environ.copy()
    for name in (
        "JWT_SECRET",
        "APP_ENV",
        "ENVIRONMENT",
        "ENV",
        "DATABASE_URL",
    ):
        env.pop(name, None)
    env["DATABASE_URL"] = "sqlite://"
    env.update(overrides)
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


# ---------------------------------------------------------------------------
# 1. JWT : validation du secret
# ---------------------------------------------------------------------------


def test_secret_absent_refuse_en_production():
    with pytest.raises(RuntimeError, match="JWT_SECRET est obligatoire"):
        validate_secret_key(None, production=True)


@pytest.mark.parametrize("value", ["", "   ", "\n\t"])
def test_secret_vide_refuse_en_production(value):
    with pytest.raises(RuntimeError, match="JWT_SECRET est obligatoire"):
        validate_secret_key(value, production=True)


def test_secret_trop_court_refuse():
    with pytest.raises(RuntimeError, match="longueur minimale"):
        validate_secret_key("A1b2C3d4E5f6G7h8", production=False)


def test_secret_placeholder_refuse():
    with pytest.raises(RuntimeError, match="placeholder"):
        validate_secret_key("change_me_with_a_long_random_string", production=False)


def test_secret_entropie_insuffisante_refusee():
    with pytest.raises(RuntimeError, match="entropie"):
        validate_secret_key("a" * (MIN_SECRET_KEY_LENGTH + 8), production=False)


def test_secret_valide_est_accepte():
    assert validate_secret_key(VALID_SECRET, production=True) == VALID_SECRET


def test_secret_absent_en_developpement_genere_une_cle_ephemere():
    with pytest.warns(RuntimeWarning):
        first = validate_secret_key(None, production=False)
    with pytest.warns(RuntimeWarning):
        second = validate_secret_key(None, production=False)

    assert len(first) >= MIN_SECRET_KEY_LENGTH
    assert len(set(first)) >= 8
    assert first != second


def test_demarrage_refuse_sans_jwt_secret_en_production():
    result = _run_python(
        "import app.core.security",
        APP_ENV="production",
    )

    assert result.returncode != 0
    assert "JWT_SECRET est obligatoire en production" in result.stderr


def test_demarrage_refuse_un_secret_faible_sans_le_divulguer():
    canary = "LEAK_CANARY_123"
    result = _run_python(
        "import app.core.security",
        APP_ENV="production",
        JWT_SECRET=canary,
    )

    assert result.returncode != 0
    assert "JWT_SECRET invalide" in result.stderr
    assert canary not in result.stderr
    assert canary not in result.stdout


def test_demarrage_developpement_sans_jwt_secret_est_tolere():
    result = _run_python(
        "import app.core.security; print('OK')",
        APP_ENV="development",
    )

    assert result.returncode == 0
    assert "OK" in result.stdout


# ---------------------------------------------------------------------------
# 2. Alembic : complétude de target_metadata
# ---------------------------------------------------------------------------


def test_target_metadata_contient_les_cinq_tables():
    from app.db.base import Base
    import app.db.models  # noqa: F401  (enregistre les tables dans Base.metadata)

    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_les_tables_du_metadata_correspondent_a_la_migration():
    from app.db.base import Base
    import app.db.models  # noqa: F401

    migration_sql = MIGRATION_FILE.read_text(encoding="utf-8")
    base_migration_tables = set(
        re.findall(r"op\.create_table\(\s*['\"]([^'\"]+)", migration_sql)
    )

    audit_migration_sql = AUDIT_MIGRATION_FILE.read_text(encoding="utf-8")
    audit_migration_tables = set(
        re.findall(
            r"op\.create_table\(\s*['\"]([^'\"]+)",
            audit_migration_sql,
        )
    )
    preinscription_migration_sql = PREINSCRIPTION_MIGRATION_FILE.read_text(
        encoding="utf-8"
    )
    preinscription_migration_tables = set(
        re.findall(
            r"op\.create_table\(\s*['\"]([^'\"]+)",
            preinscription_migration_sql,
        )
    )
    appointment_migration_sql = APPOINTMENT_MIGRATION_FILE.read_text(
        encoding="utf-8"
    )
    appointment_migration_tables = set(
        re.findall(
            r"op\.create_table\(\s*['\"]([^'\"]+)",
            appointment_migration_sql,
        )
    )

    assert base_migration_tables == EXPECTED_BASE_TABLES
    assert audit_migration_tables == {"admin_audit_events"}
    assert preinscription_migration_tables == {"preinscriptions"}
    assert appointment_migration_tables == {
        "appointment_slots",
        "appointments",
    }

    interview_migration_tables = set()
    for migration_file in SA77_MIGRATION_FILES:
        interview_migration_tables |= set(
            re.findall(
                r"CREATE TABLE\s+([A-Za-z_][A-Za-z0-9_]*)",
                migration_file.read_text(encoding="utf-8"),
            )
        )
    assert interview_migration_tables == EXPECTED_INTERVIEW_TABLES

    agent_migration_tables = set(
        re.findall(
            r"op\.create_table\(\s*['\"]([^'\"]+)",
            AGENT_TOOLS_MIGRATION_FILE.read_text(encoding="utf-8"),
        )
    )
    assert agent_migration_tables == EXPECTED_AGENT_TABLES
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_alembic_charge_le_metadata_complet():
    """``app.db.models`` doit exposer tous les modèles."""
    from app.db import models

    assert set(models.__all__) == {
        "AdminAuditEvent",
        "AgentToolCall",
        "AgentToolConfig",
        "Appointment",
        "AppointmentSlot",
        "EquivalenceRequest",
        "EquivalenceDocument",
        "EquivalenceReport",
        "EquivalenceDecision",
        "ExtractedCourse",
        "Preinscription",
        "User",
        "GuestSession",
        "Conversation",
        "ConversationProfile",
        "EvaluationCriteria",
        "EvaluationCriterionScore",
        "CompetencyReport",
        "InterviewAnswer",
        "InterviewEvaluation",
        "InterviewQuestion",
        "InterviewSession",
        "Message",
        "Document",
        "DocumentChunk",
        "MessageFeedback",
        "FeedbackAnalysisRun",
        "FeedbackAnalysisItem",
    }
    assert models.User.__tablename__ == "users"
    assert models.GuestSession.__tablename__ == "guest_sessions"
    assert models.Conversation.__tablename__ == "conversations"
    assert (
        models.ConversationProfile.__tablename__ == "conversation_profiles"
    )
    assert models.Message.__tablename__ == "messages"
    assert models.AdminAuditEvent.__tablename__ == "admin_audit_events"
    assert models.Appointment.__tablename__ == "appointments"
    assert models.AppointmentSlot.__tablename__ == "appointment_slots"
    assert models.EquivalenceRequest.__tablename__ == "equivalence_requests"
    assert models.EquivalenceDocument.__tablename__ == "equivalence_documents"
    assert models.ExtractedCourse.__tablename__ == "extracted_courses"
    assert models.EquivalenceReport.__tablename__ == "equivalence_reports"
    assert models.EquivalenceDecision.__tablename__ == "equivalence_decisions"
    assert models.Preinscription.__tablename__ == "preinscriptions"
    assert models.InterviewEvaluation.__tablename__ == "interview_evaluations"
    assert (
        models.EvaluationCriterionScore.__tablename__
        == "evaluation_criterion_scores"
    )
    assert models.CompetencyReport.__tablename__ == "competency_reports"


# ---------------------------------------------------------------------------
# 3. Route de debug
# ---------------------------------------------------------------------------


def test_route_debug_presente_hors_production():
    from app.main import app

    assert "/test-error" in app.openapi()["paths"]


def test_route_debug_absente_en_production():
    code = (
        "from app.main import app\n"
        "paths = app.openapi()['paths']\n"
        "assert '/test-error' not in paths\n"
        "assert '/api/formations' in paths\n"
        "print(len(paths))\n"
    )
    result = _run_python(
        code,
        APP_ENV="production",
        JWT_SECRET=VALID_SECRET,
    )

    assert result.returncode == 0, result.stderr
    assert int(result.stdout.strip()) >= 22


# ---------------------------------------------------------------------------
# 4. SA-77 : cohérence des migrations Alembic et parité ORM
# ---------------------------------------------------------------------------

ALEMBIC_DIR = BACKEND_DIR / "alembic"

# Identifiants SA-77 (12 hexadécimaux, conformes à la convention du projet et
# à la limite ``VARCHAR(32)`` d'Alembic pour ``alembic_version.version_num``).
# Chaîne linéaire : c9e6f4a12d30 -> a1b2c3d4e5f6 -> b2c3d4e5f6a7
#                  -> c3d4e5f6a7b8 -> d4e5f6a7b8c9
SA77_REVISIONS = {
    "a1b2c3d4e5f6": "c9e6f4a12d30",
    "b2c3d4e5f6a7": "a1b2c3d4e5f6",
    "c3d4e5f6a7b8": "b2c3d4e5f6a7",
    "d4e5f6a7b8c9": "c3d4e5f6a7b8",
}
SA77_HEAD = "d4e5f6a7b8c9"
SA77_PARENT = "c9e6f4a12d30"
UNIQUE_INDEX_NAME = "uq_interview_answers_session_question"


def _load_script_directory():
    """Construire le graphe Alembic depuis les fichiers (sans connexion DB)."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    return ScriptDirectory.from_config(config)


def _all_revisions(script) -> dict[str, str | None]:
    return {
        rev.revision: rev.down_revision
        for rev in script.walk_revisions(base="base", head="heads")
    }


def test_sa77_migration_revisions_are_unique_and_at_most_32_chars():
    """Chaque révision SA-77 doit être unique et compatible VARCHAR(32)."""
    revisions = _all_revisions(_load_script_directory())

    # Toutes les révisions SA-77 sont chargées par Alembic.
    assert set(SA77_REVISIONS).issubset(revisions)

    # Limite Alembic par défaut (alembic/ddl/impl.py : String(32)).
    for revision_id in SA77_REVISIONS:
        assert len(revision_id) <= 32, (
            f"Révision SA-77 trop longue pour alembic_version : "
            f"{revision_id} ({len(revision_id)} caractères)"
        )
        assert re.fullmatch(r"[0-9a-f]{12}", revision_id), (
            f"Révision SA-77 non conforme (12 hex attendus) : {revision_id}"
        )

    # Aucune collision avec les révisions non-SA-77 du projet.
    other = set(revisions) - set(SA77_REVISIONS)
    assert not (set(SA77_REVISIONS) & other)

    # Unicité globale du graphe.
    all_ids = list(revisions)
    assert len(all_ids) == len(set(all_ids))


def test_sa77_migration_chain_is_linear_and_preserves_parent():
    """La chaîne SA-77 doit rester linéaire et rattachée à c9e6f4a12d30."""
    revisions = _all_revisions(_load_script_directory())

    for revision_id, expected_parent in SA77_REVISIONS.items():
        assert revisions[revision_id] == expected_parent, (
            f"{revision_id} doit avoir down_revision={expected_parent}, "
            f"obtenu {revisions[revision_id]}"
        )

    # Le parent de la première migration SA-77 reste inchangé.
    assert revisions["a1b2c3d4e5f6"] == SA77_PARENT
    assert revisions[SA77_HEAD] == "c3d4e5f6a7b8"


def test_alembic_constructs_migration_graph_without_error():
    """Alembic doit reconstruire le graphe et exposer une tête unique."""
    script = _load_script_directory()

    heads = script.get_heads()
    assert len(heads) == 1, f"Tête de migration non unique : {heads}"
    # Depuis la fusion du sprint 2, la tête unique est la migration de fusion :
    # on vérifie seulement que la tête SA-77 fait bien partie de son historique.
    historique = {rev.revision for rev in script.iterate_revisions(heads[0], "base")}
    assert SA77_HEAD in historique

    first = script.get_revision("a1b2c3d4e5f6")
    assert first is not None
    assert first.down_revision == SA77_PARENT

    head = script.get_revision(SA77_HEAD)
    assert head is not None
    assert head.down_revision == "c3d4e5f6a7b8"


def test_interview_answer_model_declares_unique_constraint():
    """Le modèle ORM doit déclarer uq_interview_answers_session_question."""
    from app.db.models.interview_answer import InterviewAnswer

    constraints = {
        constraint.name: constraint
        for constraint in InterviewAnswer.__table__.constraints
        if constraint.name
    }
    assert UNIQUE_INDEX_NAME in constraints

    columns = [
        column.name
        for column in constraints[UNIQUE_INDEX_NAME].columns
    ]
    assert columns == ["session_id", "question_id"]


def test_interview_answer_constraint_matches_migration():
    """Nom et ordre des colonnes doivent être identiques migration/ORM."""
    from app.db.models.interview_answer import InterviewAnswer

    migration_sql = SA77_MIGRATION_FILES[2].read_text(encoding="utf-8")
    match = re.search(
        r"CREATE\s+UNIQUE\s+INDEX\s+(\w+)\s+ON\s+interview_answers\s*"
        r"\(([^)]+)\)",
        migration_sql,
        re.IGNORECASE,
    )
    assert match is not None, "Index unique absent de la migration 20241203"

    assert match.group(1) == UNIQUE_INDEX_NAME
    migration_columns = [
        column.strip() for column in match.group(2).split(",")
    ]
    assert migration_columns == ["session_id", "question_id"]

    constraints = {
        constraint.name: constraint
        for constraint in InterviewAnswer.__table__.constraints
        if constraint.name
    }
    orm_columns = [
        column.name
        for column in constraints[UNIQUE_INDEX_NAME].columns
    ]
    assert orm_columns == migration_columns

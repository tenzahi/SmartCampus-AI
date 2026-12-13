"""SA-67 : la migration crée bien les tables des outils de l'agent dans PostgreSQL."""
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agent import config, guard
from app.agent.registry import REGISTRY, ToolContext
from app.db.models import AgentToolCall, AgentToolConfig
from epic23_test_support import alembic_head


def test_migration_cree_les_tables_comme_les_modeles(test_postgres_engine):
    with test_postgres_engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
    assert revision == alembic_head()

    inspecteur = inspect(test_postgres_engine)
    for modele in (AgentToolConfig, AgentToolCall):
        colonnes = {c["name"] for c in inspecteur.get_columns(modele.__tablename__, schema="public")}
        assert colonnes == set(modele.__table__.columns.keys())
    index = {i["name"] for i in inspecteur.get_indexes("agent_tool_calls", schema="public")}
    assert {"ix_agent_tool_calls_created_at", "ix_agent_tool_calls_tool_name"} <= index


@pytest.fixture
def db(test_postgres_engine):
    with test_postgres_engine.connect() as connection:
        transaction = connection.begin()
        try:
            yield Session(bind=connection.execution_options(schema_translate_map={None: "public"}))
        finally:
            transaction.rollback()


def test_reglage_et_journal_dans_postgres(db):
    db.add(AgentToolConfig(tool_name="detail_formation", enabled=False, roles=["candidate"], max_calls_per_hour=5))
    db.flush()

    ctx = ToolContext(db=db, conv_id="conv-pg", role="candidate")
    assert ctx.journal_en_base is True
    assert config.config_outil(ctx, REGISTRY["detail_formation"]) == config.OutilConfig(
        actif=False, roles=("candidate",), max_appels_par_heure=5
    )
    guard.journaliser(ctx, "detail_formation", {"nom": "Génie"}, "outil_desactive", 0.01)
    ligne = db.query(AgentToolCall).filter_by(conversation_id="conv-pg").one()
    assert ligne.decision == "outil_desactive" and ligne.arguments == {"nom": "Génie"}


def test_limite_d_appels_controlee_par_la_base(db):
    db.add(AgentToolConfig(tool_name="lister_programmes", roles=[], max_calls_per_hour=0))
    with pytest.raises(IntegrityError):
        db.flush()

"""SA-67 : l'administration règle les outils de l'agent, le garde applique ces réglages,
et chaque demande d'outil est enregistrée dans le journal consultable par l'administration."""
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.agent import config, guard, orchestrator
from app.agent.registry import REGISTRY, ToolContext
from app.db.models import AdminAuditEvent, AgentToolCall
from epic23_test_support import jwt_headers, login_candidate, register_candidate, set_user_role

URL = "/api/admin/agent-tools"
OUTILS = ["detail_formation", "lister_programmes", "proposer_orientation", "rechercher_documents"]


def compte(client, sqlite_sessions, email: str, role: str | None) -> dict:
    inscrit = register_candidate(client, email)
    if role:
        set_user_role(sqlite_sessions, inscrit["user_id"], role)
    return jwt_headers(login_candidate(client, email)["access_token"])


def appel(nom: str, arguments: dict | None = None) -> dict:
    return {"function": {"name": nom, "arguments": arguments or {}}}


def test_seuls_admin_et_responsable_ont_acces(epic23_app, fake_redis, sqlite_sessions):
    client = epic23_app(fake_redis)
    admin = compte(client, sqlite_sessions, "admin-agent@example.com", "admin")
    responsable = compte(client, sqlite_sessions, "nau-agent@example.com", "responsable_nau")
    candidat = compte(client, sqlite_sessions, "cand-agent@example.com", None)

    assert client.get(URL).status_code == 401
    assert client.get(URL, headers=candidat).status_code == 403
    assert client.get(f"{URL}/journal", headers=candidat).status_code == 403
    reglage = {"enabled": False, "roles": [], "max_calls_per_hour": 5}
    assert client.put(f"{URL}/lister_programmes", headers=candidat, json=reglage).status_code == 403
    assert client.get(URL, headers=admin).status_code == 200
    assert client.get(URL, headers=responsable).status_code == 200
    assert client.put(f"{URL}/lister_programmes", headers=responsable, json=reglage).status_code == 200


def test_liste_des_outils_avec_valeurs_par_defaut(epic23_app, fake_redis, sqlite_sessions):
    client = epic23_app(fake_redis)
    admin = compte(client, sqlite_sessions, "admin-liste@example.com", "admin")

    r = client.get(URL, headers=admin)
    assert r.status_code == 200, r.text
    outils = r.json()
    assert [o["name"] for o in outils] == OUTILS
    for outil in outils:
        assert outil["enabled"] is True
        assert outil["roles"] == ["visiteur", "candidate"]
        assert outil["max_calls_per_hour"] == config.MAX_APPELS_PAR_HEURE
        assert outil["customized"] is False and outil["mutates"] is False
        assert outil["description"]


def test_reglage_enregistre_trace_et_applique_par_le_garde(epic23_app, fake_redis, sqlite_sessions):
    client = epic23_app(fake_redis)
    admin = compte(client, sqlite_sessions, "admin-reglage@example.com", "admin")

    r = client.put(
        f"{URL}/rechercher_documents",
        headers=admin,
        json={"enabled": False, "roles": ["candidate", "candidate"], "max_calls_per_hour": 10},
    )
    assert r.status_code == 200, r.text
    outil = r.json()
    assert outil["enabled"] is False and outil["roles"] == ["candidate"]
    assert outil["max_calls_per_hour"] == 10 and outil["customized"] is True
    assert outil["updated_by_email"] == "admin-reglage@example.com"
    liste = {o["name"]: o for o in client.get(URL, headers=admin).json()}
    assert liste["rechercher_documents"]["enabled"] is False
    assert liste["lister_programmes"]["customized"] is False

    with sqlite_sessions() as db:
        audit = db.scalars(select(AdminAuditEvent).where(AdminAuditEvent.action == "agent_tool.updated")).all()
        assert len(audit) == 1 and "rechercher_documents" in audit[0].description

    # Le garde lit le réglage : l'outil n'est plus proposé au modèle et son exécution est refusée
    with sqlite_sessions() as db:
        ctx = ToolContext(db=db, conv_id="conv-sa67", role="candidate")
        assert "rechercher_documents" not in orchestrator.outils_autorises(ctx)
        assert "lister_programmes" in orchestrator.outils_autorises(ctx)
        r = orchestrator.execute_tool(appel("rechercher_documents", {"question": "frais"}), ctx)
        assert r["statut"] == "outil_desactive"
        db.commit()

    journal = client.get(f"{URL}/journal", headers=admin).json()
    assert journal["decisions"] == {"outil_desactive": 1}
    ligne = journal["items"][0]
    assert ligne["tool_name"] == "rechercher_documents" and ligne["role"] == "candidate"
    assert ligne["conversation_id"] == "conv-sa67" and ligne["arguments"] == {"question": "frais"}


def test_roles_choisis_par_l_administration(epic23_app, fake_redis, sqlite_sessions):
    client = epic23_app(fake_redis)
    admin = compte(client, sqlite_sessions, "admin-roles@example.com", "admin")
    r = client.put(
        f"{URL}/lister_programmes",
        headers=admin,
        json={"enabled": True, "roles": ["candidate"], "max_calls_per_hour": 2},
    )
    assert r.status_code == 200, r.text

    with sqlite_sessions() as db:
        visiteur = ToolContext(db=db, role="visiteur")
        candidat = ToolContext(db=db, role="candidate")
        spec = REGISTRY["lister_programmes"]
        assert guard.outil_propose(spec, visiteur) is False
        assert guard.outil_propose(spec, candidat) is True
        assert config.config_outil(candidat, spec).max_appels_par_heure == 2
        assert config.config_outil(candidat, REGISTRY["detail_formation"]) == config.OutilConfig()


def test_validation_du_reglage(epic23_app, fake_redis, sqlite_sessions):
    client = epic23_app(fake_redis)
    admin = compte(client, sqlite_sessions, "admin-valide@example.com", "admin")
    bon = {"enabled": True, "roles": ["visiteur"], "max_calls_per_hour": 30}

    assert client.put(f"{URL}/supprimer_tout", headers=admin, json=bon).status_code == 404
    assert client.put(f"{URL}/lister_programmes", headers=admin, json={**bon, "roles": ["admin"]}).status_code == 422
    assert client.put(f"{URL}/lister_programmes", headers=admin, json={**bon, "max_calls_per_hour": 0}).status_code == 422
    assert client.put(f"{URL}/lister_programmes", headers=admin, json={**bon, "max_calls_per_hour": 501}).status_code == 422
    assert client.get(f"{URL}/journal?limit=0", headers=admin).status_code == 422


def test_journal_plus_recent_d_abord_et_filtre(epic23_app, fake_redis, sqlite_sessions):
    client = epic23_app(fake_redis)
    admin = compte(client, sqlite_sessions, "admin-journal@example.com", "admin")

    with sqlite_sessions() as db:
        ctx = ToolContext(db=db, conv_id="conv-j", role="visiteur")
        guard.journaliser(ctx, "lister_programmes", {}, "execute", 0.1234)
        guard.journaliser(ctx, "detail_formation", {"nom": "Génie Informatique"}, "execute", 0.5)
        guard.journaliser(ctx, "detail_formation", {"nom": "x" * 500}, "limite_atteinte", 0.0)
        db.commit()
        assert db.scalar(select(AgentToolCall).where(AgentToolCall.tool_name == "lister_programmes")).duration_ms == 123

    tout = client.get(f"{URL}/journal", headers=admin).json()
    assert [i["tool_name"] for i in tout["items"]] == ["detail_formation", "detail_formation", "lister_programmes"]
    assert tout["decisions"] == {"execute": 2, "limite_atteinte": 1}
    assert len(tout["items"][0]["arguments"]["nom"]) == config.MAX_CARACTERES_PARAMETRE

    filtre = client.get(f"{URL}/journal?tool_name=detail_formation&limit=1", headers=admin).json()
    assert len(filtre["items"]) == 1 and filtre["items"][0]["decision"] == "limite_atteinte"
    assert filtre["decisions"] == {"execute": 1, "limite_atteinte": 1}


def test_sans_les_tables_l_agent_garde_les_valeurs_par_defaut():
    """Migration non appliquée : pas d'erreur, valeurs par défaut, journal dans les logs seulement."""
    engine = create_engine("sqlite://")
    with Session(engine) as db:
        ctx = ToolContext(db=db, role="visiteur")
        assert config.charger_reglages(ctx) == {}
        assert ctx.journal_en_base is False
        assert guard.outil_propose(REGISTRY["lister_programmes"], ctx) is True
        guard.journaliser(ctx, "lister_programmes", {}, "execute", 0.0)   # ne lève rien
        assert not db.new

    ctx = ToolContext(db=None)
    assert config.config_outil(ctx, REGISTRY["detail_formation"]) == config.OutilConfig()
    guard.journaliser(ctx, "detail_formation", {}, "execute", 0.0)


def test_reglages_lus_une_seule_fois_par_message(sqlite_sessions):
    with sqlite_sessions() as db:
        ctx = ToolContext(db=db)
        premier = config.charger_reglages(ctx)
        assert config.charger_reglages(ctx) is premier


def test_apercu_des_parametres():
    apercu = config.apercu_parametres({f"p{i}": "y" * 300 for i in range(10)} | {"n": 3})
    assert len(apercu) == config.MAX_PARAMETRES_JOURNAL
    assert all(len(v) <= config.MAX_CARACTERES_PARAMETRE for v in apercu.values())
    assert config.apercu_parametres({"n": 3}) == {"n": "3"}
    assert config.apercu_parametres(None) == {}

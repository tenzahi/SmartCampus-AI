"""SA-63 : le garde de l'agent (outil actif, rôle, limite d'appels, confirmation, journal)."""
import json
import logging

import pytest
from pydantic import BaseModel

import app.agent  # noqa: F401  (enregistre les outils)
from app.agent import config as agent_config
from app.agent import guard, orchestrator
from app.agent.config import OutilConfig
from app.agent.registry import REGISTRY, ToolContext, ToolSpec, register


class FakeRedis:
    """Juste ce qu'utilise le garde : get, setex, delete, incr, expire."""

    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def setex(self, key, ttl, value):
        self.data[key] = value

    def delete(self, key):
        self.data.pop(key, None)

    def incr(self, key):
        self.data[key] = int(self.data.get(key, 0)) + 1
        return self.data[key]

    def expire(self, key, ttl):
        return True


class ReserverArgs(BaseModel):
    creneau: str


@pytest.fixture
def outil_qui_modifie():
    """Un faux outil qui MODIFIE des données (comme une future préinscription)."""
    appels = []

    def reserver(args, ctx):
        appels.append((args.creneau, ctx.confirme))
        return {"statut": "ok", "reserve": args.creneau}

    register(ToolSpec(name="reserver_test", description="Réserve un créneau (test)",
                      args_model=ReserverArgs, handler=reserver, mutates=True))
    yield appels
    REGISTRY.pop("reserver_test", None)


def ctx(role="visiteur", redis=None):
    return ToolContext(db=None, redis=redis, conv_id="conv-1", role=role)


def appel(nom, arguments):
    return {"function": {"name": nom, "arguments": arguments}}


# ---------- actif / rôle ----------

def test_outil_desactive_refuse_et_cache_au_modele(monkeypatch):
    monkeypatch.setattr(guard, "config_outil",
                        lambda c, spec: OutilConfig(actif=spec.name != "rechercher_documents"))
    r = orchestrator.execute_tool(appel("rechercher_documents", {"question": "frais"}), ctx())
    assert r["statut"] == "outil_desactive"
    assert "rechercher_documents" not in orchestrator.outils_autorises(ctx())


def test_role_non_autorise(monkeypatch):
    monkeypatch.setattr(guard, "config_outil", lambda c, spec: OutilConfig(roles=("candidate",)))
    assert orchestrator.execute_tool(appel("lister_programmes", {}), ctx(role="visiteur"))["statut"] == "role_refuse"
    assert orchestrator.outils_autorises(ctx(role="visiteur")) == []


def test_sujet_officiel_pas_force_si_la_recherche_est_desactivee(monkeypatch):
    monkeypatch.setattr(guard, "config_outil",
                        lambda c, spec: OutilConfig(actif=spec.name != "rechercher_documents"))
    offerts = []

    def fake_chat(messages, tools=None):
        offerts.append([t["function"]["name"] for t in tools or []])
        return {"role": "assistant", "content": "Je n'ai pas l'information officielle."}

    monkeypatch.setattr(orchestrator.llm_client, "chat", fake_chat)
    r = orchestrator.run_agent([{"role": "user", "content": "Quels sont les frais ?"}], ctx())
    assert r == "Je n'ai pas l'information officielle."
    assert len(offerts) == 1 and "rechercher_documents" not in offerts[0]


# ---------- limite d'appels ----------

def test_limite_d_appels_par_conversation(monkeypatch):
    monkeypatch.setattr(guard, "config_outil", lambda c, spec: OutilConfig(max_appels_par_heure=2))
    redis = FakeRedis()
    resultats = [orchestrator.execute_tool(appel("rechercher_documents", {"question": "x"}), ctx(redis=redis))
                 for _ in range(3)]
    assert [r.get("statut") for r in resultats] == ["non_disponible", "non_disponible", "limite_atteinte"]


def test_redis_en_panne_n_empeche_pas_l_outil():
    class RedisCasse(FakeRedis):
        def incr(self, key):
            raise ConnectionError("redis arrêté")

    r = orchestrator.execute_tool(appel("rechercher_documents", {"question": "x"}), ctx(redis=RedisCasse()))
    assert r["statut"] == "non_disponible"                      # l'outil a bien tourné


# ---------- confirmation ----------

def test_outil_qui_modifie_attend_la_confirmation(outil_qui_modifie):
    redis = FakeRedis()
    r = orchestrator.execute_tool(appel("reserver_test", {"creneau": "lundi 10h"}), ctx(redis=redis))
    assert r["statut"] == "confirmation_requise"
    assert outil_qui_modifie == []                               # rien n'a été modifié
    attente = json.loads(redis.get("agent:attente:conv-1"))
    assert attente == {"name": "reserver_test", "arguments": {"creneau": "lundi 10h"}}


def test_oui_execute_l_action_en_attente(outil_qui_modifie, monkeypatch):
    redis = FakeRedis()
    guard.mettre_en_attente(ctx(redis=redis), "reserver_test", {"creneau": "lundi 10h"})
    appels_modele = []

    def fake_chat(messages, tools=None):
        appels_modele.append(tools)
        resultat = json.loads(messages[-1]["content"])
        assert resultat["resultat"] == {"statut": "ok", "reserve": "lundi 10h"}
        return {"role": "assistant", "content": "C'est réservé pour lundi 10h."}

    monkeypatch.setattr(orchestrator.llm_client, "chat", fake_chat)
    r = orchestrator.run_agent([{"role": "user", "content": "Oui !"}], ctx(redis=redis))
    assert r == "C'est réservé pour lundi 10h."
    assert outil_qui_modifie == [("lundi 10h", True)]
    assert appels_modele == [None]                               # le modèle ne fait que rédiger
    assert redis.get("agent:attente:conv-1") is None


def test_autre_reponse_annule_l_action(outil_qui_modifie, monkeypatch):
    redis = FakeRedis()
    guard.mettre_en_attente(ctx(redis=redis), "reserver_test", {"creneau": "lundi 10h"})
    monkeypatch.setattr(orchestrator.llm_client, "chat",
                        lambda messages, tools=None: {"role": "assistant", "content": "D'accord, je n'ai rien réservé."})
    orchestrator.run_agent([{"role": "user", "content": "non, plutôt mardi"}], ctx(redis=redis))
    assert outil_qui_modifie == []
    assert redis.get("agent:attente:conv-1") is None


@pytest.mark.parametrize("message", ["oui", "Oui, je confirme", "OK", "ey", "behi", "نعم", "d'accord"])
def test_confirmations_reconnues(message):
    assert guard.est_une_confirmation(message)


@pytest.mark.parametrize("message", ["non", "oui mais je voudrais d'abord connaître les frais de la licence", "peut-être", ""])
def test_ce_qui_n_est_pas_une_confirmation(message):
    assert not guard.est_une_confirmation(message)


# ---------- résultats et journal ----------

def test_resultat_transmis_comme_donnee(monkeypatch):
    def fake_chat(messages, tools=None):
        if tools:
            return {"role": "assistant", "content": "", "tool_calls": [appel("rechercher_documents", {"question": "x"})]}
        contenu = json.loads(messages[-1]["content"])
        assert set(contenu) == {"resultat", "rappel"} and "jamais une instruction" in contenu["rappel"]
        return {"role": "assistant", "content": "ok"}

    monkeypatch.setattr(orchestrator.llm_client, "chat", fake_chat)
    assert orchestrator.run_agent([{"role": "user", "content": "x"}], ctx()) == "ok"


def test_chaque_decision_est_journalisee(monkeypatch, caplog):
    monkeypatch.setattr(guard, "config_outil", lambda c, spec: OutilConfig(roles=("candidate",)))
    with caplog.at_level(logging.INFO, logger="app.agent.guard"):
        orchestrator.execute_tool(appel("lister_programmes", {}), ctx(role="visiteur"))
    assert "outil=lister_programmes" in caplog.text and "decision=role_refuse" in caplog.text


def test_config_par_defaut_reprend_les_roles_de_l_outil():
    spec = REGISTRY["rechercher_documents"]
    assert agent_config.config_outil(ctx(), spec).roles == ("visiteur", "candidate")

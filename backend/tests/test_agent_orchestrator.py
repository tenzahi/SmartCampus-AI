import json

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

import app.agent  # noqa: F401  (enregistre les outils)
from app.agent import orchestrator
from app.agent.registry import REGISTRY, ToolContext, ollama_tools
from app.agent.tools_formations import ListerProgrammesArgs, lister_programmes


def ctx(db=None):
    return ToolContext(db=db)


def reply_outil(nom, arguments):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": nom, "arguments": arguments}}]}


def test_outils_decrits_pour_le_modele():
    tools = ollama_tools()
    noms = {t["function"]["name"] for t in tools}
    assert {"lister_programmes", "rechercher_documents"} <= noms
    assert all(t["function"]["description"] and t["function"]["parameters"] for t in tools)


def test_reponse_directe_sans_outil(monkeypatch):
    appels = []

    def fake_chat(messages, tools=None):
        appels.append(tools)
        return {"role": "assistant", "content": " Bonjour ! "}

    monkeypatch.setattr(orchestrator.llm_client, "chat", fake_chat)
    assert orchestrator.run_agent([{"role": "user", "content": "Salut"}], ctx()) == "Bonjour !"
    assert len(appels) == 1                                   # un seul appel au modèle


def test_appel_outil_puis_reponse(monkeypatch):
    appels = []

    def fake_chat(messages, tools=None):
        appels.append(tools)
        if tools:
            return reply_outil("rechercher_documents", {"question": "conditions ingénieur"})
        dernier = messages[-1]
        assert dernier["role"] == "tool" and "non_disponible" in dernier["content"]   # le résultat est transmis
        return {"role": "assistant", "content": "Je n'ai pas l'information officielle."}

    monkeypatch.setattr(orchestrator.llm_client, "chat", fake_chat)
    answer = orchestrator.run_agent([{"role": "user", "content": "Conditions d'accès ?"}], ctx())
    assert "pas l'information" in answer
    assert len(appels) == 2 and appels[1] is None              # exactement 2 appels, le second sans outils


def test_parametres_en_texte_json_acceptes():
    r = orchestrator.execute_tool({"function": {"name": "rechercher_documents", "arguments": '{"question": "tarifs"}'}}, ctx())
    assert "erreur" not in r


def test_outil_inconnu():
    r = orchestrator.execute_tool({"function": {"name": "supprimer_tout", "arguments": {}}}, ctx())
    assert "outil inconnu" in r["erreur"]


def test_parametres_invalides():
    r = orchestrator.execute_tool({"function": {"name": "rechercher_documents", "arguments": {}}}, ctx())
    assert "paramètres invalides" in r["erreur"]


def test_parametres_illisibles():
    r = orchestrator.execute_tool({"function": {"name": "rechercher_documents", "arguments": "pas du json"}}, ctx())
    assert "illisibles" in r["erreur"]


def test_outil_qui_plante_ne_casse_pas_le_chat(monkeypatch):
    def boom(args, c):
        raise RuntimeError("panne")

    monkeypatch.setattr(REGISTRY["rechercher_documents"], "handler", boom)
    r = orchestrator.execute_tool({"function": {"name": "rechercher_documents", "arguments": {"question": "x"}}}, ctx())
    assert r == {"erreur": "l'outil a échoué"}


def test_limite_d_outils_par_message(monkeypatch):
    contenus = []

    def fake_chat(messages, tools=None):
        if tools:
            return {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "rechercher_documents", "arguments": {"question": str(i)}}} for i in range(4)]}
        contenus.extend(m["content"] for m in messages if m["role"] == "tool")
        return {"role": "assistant", "content": "ok"}

    monkeypatch.setattr(orchestrator.llm_client, "chat", fake_chat)
    orchestrator.run_agent([{"role": "user", "content": "x"}], ctx())
    assert sum("limite d'outils atteinte" in c for c in contenus) == 4 - orchestrator.MAX_TOOL_CALLS


def test_reponse_vide_du_modele(monkeypatch):
    monkeypatch.setattr(orchestrator.llm_client, "chat", lambda m, tools=None: {"role": "assistant", "content": ""})
    assert orchestrator.run_agent([{"role": "user", "content": "x"}], ctx()) == orchestrator.FALLBACK_ANSWER


def test_lister_programmes_sur_une_base_de_test():
    engine = create_engine("sqlite://")
    with Session(engine) as db:
        db.execute(text("CREATE TABLE programmes (id INTEGER PRIMARY KEY, etablissement TEXT, nom TEXT, niveau TEXT, description TEXT)"))
        db.execute(text("INSERT INTO programmes (etablissement, nom, niveau, description) VALUES ('IIT','A','Licence','d1'),('ISB','B','Licence','d2')"))
        r = lister_programmes(ListerProgrammesArgs(etablissement="iit"), ctx(db))
        assert r["statut"] == "ok" and [p["nom"] for p in r["programmes"]] == ["A"]    # on teste la structure, pas les données réelles
        vide = lister_programmes(ListerProgrammesArgs(niveau="Ingénierie"), ctx(db))
        assert vide == {"statut": "non_disponible"}
def test_sujet_officiel_force_la_recherche(monkeypatch):
    appels = []

    def fake_chat(messages, tools=None):
        appels.append(tools)
        if tools:
            return {"role": "assistant", "content": "Un instant, je vérifie."}   # le modèle oublie l'outil
        assert messages[-1]["role"] == "tool" and "non_disponible" in messages[-1]["content"]
        return {"role": "assistant", "content": "Je n'ai pas l'information officielle."}

    monkeypatch.setattr(orchestrator.llm_client, "chat", fake_chat)
    reponse = orchestrator.run_agent([{"role": "user", "content": "Quelles sont les conditions d'accès ?"}], ctx())
    assert "pas l'information" in reponse and len(appels) == 2
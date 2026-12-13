"""SA-66 : parcours d'orientation personnalisée (calcul fait par le backend)."""
import json

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

import app.agent  # noqa: F401  (enregistre les outils)
from app.agent import orchestrator, orientation
from app.agent.registry import REGISTRY, ToolContext
from app.agent.tools_orientation import ProposerOrientationArgs, profil_complet, proposer_orientation

BAC_SCIENTIFIQUE = "BAC (Math – Sciences – Informatique – Technique)"
BAC_AVEC_ECO = "BAC (Math – Sciences – Informatique – économie & Gestion – Technique)"


def formation(nom, prerequis, description="", specialites=(), etab="IIT"):
    return {"nom": nom, "etablissement": etab, "niveau": "Licence", "description": description,
            "specialites": list(specialites), "prerequis": [prerequis] if prerequis else [], "frais": []}


CATALOGUE = [
    formation("Big Data et Analyse de Données", BAC_AVEC_ECO, "Data et intelligence artificielle"),
    formation("Réseaux et Cybersécurité", BAC_AVEC_ECO, "Sécurité des réseaux"),
    formation("Licence en Mécatronique & Systèmes Intelligents", BAC_SCIENTIFIQUE, "Robotique"),
    formation("Génie Informatique", "Prépa|Licence|Mastère", "Ingénieur en informatique"),
    formation("Architecture", "Bac +", "Conception de bâtiments"),
    formation("Licence en Gestion (LNG)", "", "Gestion des entreprises", etab="ISB"),
]


# ---------- le calcul ----------

def test_profil_incomplet_dit_quoi_demander():
    assert orientation.classer(CATALOGUE, {}) == {
        "statut": "profil_incomplet", "manquant": ["section du bac", "centres d'intérêt"]}
    assert orientation.classer(CATALOGUE, {"bac_section": "Mathématiques"})["manquant"] == ["centres d'intérêt"]


def test_bac_math_et_ia_propose_big_data_et_garde_l_ingenieur_pour_plus_tard():
    r = orientation.classer(CATALOGUE, {"bac_section": "Mathématiques",
                                        "interets": ["intelligence artificielle", "informatique"]})
    noms = [p["nom"] for p in r["propositions"]]
    assert r["statut"] == "ok"
    assert noms[0] == "Big Data et Analyse de Données"                     # 2 intérêts correspondent
    assert len(noms) <= orientation.NB_PROPOSITIONS and "Architecture" not in noms   # aucun intérêt commun
    assert [p["nom"] for p in r["plus_tard"]] == ["Génie Informatique"]     # après une prépa ou une licence
    assert r["propositions"][0]["acces"] == "accessible"
    assert any("intelligence artificielle" in raison for raison in r["propositions"][0]["raisons"])
    assert orientation.SEUIL_NON_PUBLIE in r["a_savoir"]


def test_bac_eco_n_ouvre_pas_une_licence_reservee_aux_bacs_scientifiques():
    r = orientation.classer(CATALOGUE, {"bac_section": "Économie et gestion", "interets": ["robotique"]})
    assert all(p["nom"] != "Licence en Mécatronique & Systèmes Intelligents" for p in r["propositions"])
    acces, explication = orientation.evaluer_acces([BAC_SCIENTIFIQUE], "Économie et gestion")
    assert acces == "non_accessible" and "ne figure pas" in explication


def test_formation_sans_prerequis_publie_est_a_verifier():
    acces, explication = orientation.evaluer_acces([], "Lettres")
    assert acces == "a_verifier" and "non publiées" in explication


def test_bac_lettres_et_gestion_propose_la_licence_isb_a_verifier():
    r = orientation.classer(CATALOGUE, {"bac_section": "Lettres", "interets": ["gestion et business"]})
    assert [p["nom"] for p in r["propositions"]] == ["Licence en Gestion (LNG)"]
    assert r["propositions"][0]["acces"] == "a_verifier"


def test_aucun_interet_commun_le_dit():
    r = orientation.classer(CATALOGUE, {"bac_section": "Mathématiques", "interets": ["santé"]})
    assert r["statut"] == "ok"
    assert any("Aucune formation ne correspond" in a for a in r["a_savoir"])


# ---------- l'outil ----------

def test_profil_complete_par_ce_que_le_modele_a_compris():
    ctx = ToolContext(db=None, profile={"interets": ["robotique"]})
    profil = profil_complet(ProposerOrientationArgs(bac_section="math", interets=["l'IA"]), ctx)
    assert profil["bac_section"] == "Mathématiques"
    assert profil["interets"] == ["robotique", "intelligence artificielle"]


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    with Session(engine) as session:
        for ddl in (
            "CREATE TABLE programmes (id INTEGER PRIMARY KEY, etablissement TEXT, nom TEXT, niveau TEXT, description TEXT)",
            "CREATE TABLE tarifs (id INTEGER PRIMARY KEY, programme_id INTEGER, montant NUMERIC, devise TEXT, "
            "type_frais TEXT, annee_academique TEXT, description TEXT, actif BOOLEAN, statut_publication TEXT, "
            "date_fin_validite DATE)",
            "CREATE TABLE conditions_admission (id INTEGER PRIMARY KEY, programme_id INTEGER, type_condition TEXT, "
            "valeur TEXT, description TEXT, actif BOOLEAN, statut_publication TEXT, date_fin_validite DATE)",
            "CREATE TABLE specialites (id INTEGER PRIMARY KEY, programme_id INTEGER, nom TEXT, actif BOOLEAN)",
        ):
            session.execute(text(ddl))
        session.execute(text(
            "INSERT INTO programmes VALUES (1,'IIT','Big Data et Analyse de Données','Licence','Data'),"
            "(2,'IIT','Génie Civil','Ingénierie','Bâtiments')"))
        session.execute(text(
            "INSERT INTO conditions_admission VALUES "
            f"(1,1,'prerequis','{BAC_AVEC_ECO}','',1,'publie',NULL),"
            "(2,2,'prerequis','Prépa|Licence|Mastère','',1,'publie',NULL)"))
        session.execute(text("INSERT INTO tarifs VALUES (1,1,667,'TND','scolarite','2025-2026','',1,'publie',NULL)"))
        yield session


def test_outil_sur_un_catalogue(db):
    ctx = ToolContext(db=db, profile={"bac_section": "Économie et gestion", "interets": ["données"]})
    r = proposer_orientation(ProposerOrientationArgs(), ctx)
    assert r["statut"] == "ok"
    (proposition,) = r["propositions"]
    assert proposition["nom"] == "Big Data et Analyse de Données"
    assert proposition["frais"][0]["montant"] == 667.0


def test_outil_profil_incomplet_sans_toucher_la_base():
    r = proposer_orientation(ProposerOrientationArgs(), ToolContext(db=None, profile={"bac_section": "Technique"}))
    assert r == {"statut": "profil_incomplet", "manquant": ["centres d'intérêt"]}


def test_l_agent_transmet_le_profil_de_la_conversation(db, monkeypatch):
    def fake_chat(messages, tools=None):
        if tools:
            assert "proposer_orientation" in [t["function"]["name"] for t in tools]
            return {"role": "assistant", "content": "",
                    "tool_calls": [{"function": {"name": "proposer_orientation", "arguments": {}}}]}
        resultat = json.loads(messages[-1]["content"])["resultat"]
        assert resultat["propositions"][0]["nom"] == "Big Data et Analyse de Données"
        return {"role": "assistant", "content": "Je te conseille Big Data."}

    monkeypatch.setattr(orchestrator.llm_client, "chat", fake_chat)
    profil = {"bac_section": "Mathématiques", "interets": ["données"]}
    r = orchestrator.run_agent([{"role": "user", "content": "Quoi étudier ?"}], ToolContext(db=db), profil)
    assert r == "Je te conseille Big Data."


def test_outil_enregistre():
    assert "proposer_orientation" in REGISTRY

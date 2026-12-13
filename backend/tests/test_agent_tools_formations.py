"""SA-65 : outils de consultation des formations (catalogue + recherche documentaire)."""
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

import app.agent  # noqa: F401  (enregistre les outils)
from app.agent import tools_formations
from app.agent.registry import REGISTRY, ToolContext
from app.agent.tools_formations import (
    DetailFormationArgs,
    RechercheArgs,
    detail_formation,
    rechercher_documents,
)


@pytest.fixture
def db():
    """Un petit catalogue en mémoire, avec les mêmes colonnes que PostgreSQL."""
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
            "INSERT INTO programmes VALUES "
            "(1,'IIT','Génie Civil','Ingénierie','Bâtiment et travaux publics'),"
            "(2,'IIT','Licence en Mécatronique & Systèmes Intelligents','Licence','Robotique'),"
            "(3,'IIT','Licence en Systèmes Électriques Intelligents & Énergies Renouvelables','Licence','Énergie'),"
            "(4,'ISB','Licence en Gestion (LNG)','Licence','Gestion'),"
            "(5,'IIT','Big Data et Analyse de Données','Licence','Données')"
        ))
        session.execute(text(
            "INSERT INTO tarifs VALUES "
            "(1,1,556,'TND','scolarite','2025-2026','',1,'publie',NULL),"
            "(2,1,234,'EUR','scolarite','2025-2026','',1,'publie',NULL),"
            "(3,1,999,'TND','scolarite','2025-2026','brouillon',1,'brouillon',NULL),"
            "(4,1,111,'TND','scolarite','2020-2021','ancien',1,'publie','2021-06-30')"
        ))
        session.execute(text(
            "INSERT INTO conditions_admission VALUES "
            "(1,1,'prerequis','Prépa|Licence|Mastère','Prérequis indiqué par l''IIT',1,'publie',NULL)"
        ))
        session.execute(text("INSERT INTO specialites VALUES (1,1,'Structures',1),(2,1,'Ancienne',0)"))
        yield session


def ctx(db=None):
    return ToolContext(db=db)


# ---------- detail_formation ----------

def test_detail_formation_sans_accents(db):
    r = detail_formation(DetailFormationArgs(nom="genie civil"), ctx(db))
    assert r["statut"] == "ok"
    (formation,) = r["formations"]
    assert formation["nom"] == "Génie Civil"
    assert formation["specialites"] == ["Structures"]                       # spécialité inactive ignorée
    assert formation["conditions_admission"][0]["valeur"] == "Prépa|Licence|Mastère"


def test_detail_formation_donne_les_deux_tarifs_publies(db):
    frais = detail_formation(DetailFormationArgs(nom="Génie Civil"), ctx(db))["formations"][0]["frais"]
    assert [(f["montant"], f["devise"], f["pour"]) for f in frais] == [
        (556.0, "DT", "étudiants tunisiens"),
        (234.0, "€", "étudiants internationaux"),
    ]                                                                       # brouillon et tarif expiré ignorés
    assert all("pas la durée des études" in f["periode"] for f in frais)  # leçon de la Q36 (SA-58)


def test_detail_formation_ambigue_demande_une_precision(db):
    r = detail_formation(DetailFormationArgs(nom="Licence"), ctx(db))
    assert r["statut"] == "precision_requise"
    assert len(r["formations_possibles"]) == 3


def test_detail_formation_filtre_etablissement(db):
    r = detail_formation(DetailFormationArgs(nom="Licence", etablissement="isb"), ctx(db))
    assert r["statut"] == "ok" and r["formations"][0]["nom"] == "Licence en Gestion (LNG)"


def test_detail_formation_inconnue(db):
    assert detail_formation(DetailFormationArgs(nom="Médecine"), ctx(db)) == {"statut": "non_disponible"}


def test_detail_formation_sans_base():
    assert detail_formation(DetailFormationArgs(nom="x"), ctx())["statut"] == "non_disponible"


def test_detail_formation_erreur_sql_annule_la_transaction():
    base = MagicMock()
    base.execute.side_effect = OperationalError("SELECT", {}, Exception("base arrêtée"))
    r = detail_formation(DetailFormationArgs(nom="Génie Civil"), ctx(base))
    assert r["statut"] == "non_disponible"
    base.rollback.assert_called_once()                                      # le chat peut continuer


# ---------- rechercher_documents ----------

def test_rechercher_documents_numerote_et_coupe_les_passages(monkeypatch):
    vus = {}

    def faux_search(db, question, top_k, etablissement):
        vus.update(question=question, top_k=top_k, etablissement=etablissement)
        return [
            {"titre_document": "fiche_iit_Génie_Civil.txt", "etablissement": "IIT", "contenu": "x" * 5000, "score": 0.8},
            {"titre_document": "fiche_iit_Architecture.txt", "etablissement": "IIT", "contenu": "Frais : 776DT", "score": 0.6},
        ]

    monkeypatch.setattr(tools_formations, "rechercher_passages", faux_search)
    r = rechercher_documents(RechercheArgs(question="frais génie civil", etablissement="IIT"), ctx(object()))
    assert r["statut"] == "ok"
    assert [p["numero"] for p in r["passages"]] == [1, 2]
    assert r["passages"][0]["source"] == "fiche_iit_Génie_Civil.txt"
    assert len(r["passages"][0]["contenu"]) == tools_formations.MAX_CARACTERES_PASSAGE
    assert vus == {"question": "frais génie civil", "top_k": tools_formations.TOP_K_PASSAGES, "etablissement": "IIT"}


def test_rechercher_documents_rien_trouve(monkeypatch):
    monkeypatch.setattr(tools_formations, "rechercher_passages", lambda *a, **k: [])
    assert rechercher_documents(RechercheArgs(question="piscine"), ctx(object())) == {"statut": "non_disponible"}


def test_rechercher_documents_ollama_arrete(monkeypatch):
    def panne(*a, **k):
        raise RuntimeError("Erreur de communication avec Ollama")

    monkeypatch.setattr(tools_formations, "rechercher_passages", panne)
    r = rechercher_documents(RechercheArgs(question="frais"), ctx(object()))
    assert r["statut"] == "non_disponible" and "indisponible" in r["raison"]


def test_rechercher_documents_erreur_sql_annule_la_transaction(monkeypatch):
    def panne(*a, **k):
        raise OperationalError("SELECT", {}, Exception("base arrêtée"))

    base = MagicMock()
    monkeypatch.setattr(tools_formations, "rechercher_passages", panne)
    assert rechercher_documents(RechercheArgs(question="frais"), ctx(base))["statut"] == "non_disponible"
    base.rollback.assert_called_once()


def test_les_trois_outils_de_consultation_sont_enregistres():
    assert {"lister_programmes", "detail_formation", "rechercher_documents"} <= set(REGISTRY)
    assert "tarif tunisien" in REGISTRY["detail_formation"].description

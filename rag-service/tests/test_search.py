"""Tests automatiques de search() (SA-53).

Ils utilisent la base de test (docker compose up -d) mais PAS Ollama :
on remplace l'embedding de la question par un faux vecteur, pour des tests rapides et stables.
Toutes les insertions sont annulées à la fin (rollback) : la base n'est pas modifiée.

Lancer depuis le dossier rag-service :  pytest -v
"""
import numpy as np
import psycopg
import pytest

import rag.search as search_module
from rag.search import get_connection, search


def vecteur(position: int) -> np.ndarray:
    """Un vecteur de 1024 zéros avec un 1 à la position donnée."""
    v = np.zeros(1024, dtype=np.float32)
    v[position] = 1.0
    return v


@pytest.fixture
def conn():
    try:
        connexion = get_connection()
    except psycopg.OperationalError:
        pytest.skip("Base de test arrêtée : lance d'abord docker compose up -d")
    yield connexion
    connexion.rollback()  # on annule tout ce que le test a inséré
    connexion.close()


def ajouter_document(cur, etablissement: str, indexed_version: int | None) -> int:
    cur.execute(
        """INSERT INTO documents (titre, etablissement, status, current_version, indexed_version)
           VALUES ('[PYTEST] doc', %s, 'indexed', 2, %s) RETURNING id""",
        (etablissement, indexed_version),
    )
    return cur.fetchone()[0]


def ajouter_chunk(cur, document_id: int, version: int, etablissement: str, contenu: str, vec) -> None:
    cur.execute(
        """INSERT INTO document_chunks
           (document_id, document_version, etablissement, titre_document, chunk_index, contenu, embedding)
           VALUES (%s, %s, %s, '[PYTEST] doc', 0, %s, %s)""",
        (document_id, version, etablissement, contenu, vec),
    )


def test_seulement_la_version_active(conn, monkeypatch):
    """Une ancienne version, même très proche de la question, ne doit jamais sortir."""
    with conn.cursor() as cur:
        doc = ajouter_document(cur, "IIT", indexed_version=1)
        # La version 1 ressemble un peu à la question, la version 2 lui ressemble exactement.
        ajouter_chunk(cur, doc, 1, "IIT", "PYTEST version 1 (active)", vecteur(10, 11))
        ajouter_chunk(cur, doc, 2, "IIT", "PYTEST version 2 (pas encore active)", vecteur(11))

    # La question ressemble exactement à la version 2...
    monkeypatch.setattr(search_module, "embed_query", lambda q: vecteur(11).tolist())
    contenus = [r.contenu for r in search("question", top_k=5, conn=conn)]

    # ... mais seule la version 1 (active) est renvoyée.
    assert "PYTEST version 1 (active)" in contenus
    assert "PYTEST version 2 (pas encore active)" not in contenus
def test_document_pas_encore_indexe_ignore(conn, monkeypatch):
    """Un document sans indexed_version (NULL) ne doit jamais sortir."""
    with conn.cursor() as cur:
        doc = ajouter_document(cur, "IIT", indexed_version=None)
        ajouter_chunk(cur, doc, 1, "IIT", "PYTEST pas indexé", vecteur(12))

    monkeypatch.setattr(search_module, "embed_query", lambda q: vecteur(12).tolist())
    contenus = [r.contenu for r in search("question", top_k=20, conn=conn)]
    assert "PYTEST pas indexé" not in contenus


def test_filtre_etablissement(conn, monkeypatch):
    with conn.cursor() as cur:
        doc_iit = ajouter_document(cur, "IIT", indexed_version=1)
        doc_isb = ajouter_document(cur, "ISB", indexed_version=1)
        ajouter_chunk(cur, doc_iit, 1, "IIT", "PYTEST IIT", vecteur(13))
        ajouter_chunk(cur, doc_isb, 1, "ISB", "PYTEST ISB", vecteur(13))

    monkeypatch.setattr(search_module, "embed_query", lambda q: vecteur(13).tolist())
    resultats = search("question", top_k=20, etablissement="isb", conn=conn)
    assert resultats, "on attend au moins un résultat ISB"
    assert all(r.etablissement == "ISB" for r in resultats)


@pytest.mark.parametrize(
    "parametres",
    [
        {"question": "   "},
        {"question": "x", "top_k": 0},
        {"question": "x", "etablissement": "ENIS"},
    ],
)
def vecteur(*positions: int) -> np.ndarray:
    """Un vecteur de 1024 zéros avec un 1 aux positions données (puis normalisé)."""
    v = np.zeros(1024, dtype=np.float32)
    v[list(positions)] = 1.0
    return v / np.linalg.norm(v)
def test_parametres_invalides(parametres):
    """Ces erreurs sont détectées avant même d'appeler Ollama ou la base."""
    with pytest.raises(ValueError):
        search(**parametres)
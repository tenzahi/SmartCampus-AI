"""SA-53 : recherche des passages pertinents dans la base vectorielle.

Étapes :
1. la question du candidat est transformée en vecteur (bge-m3) ;
2. PostgreSQL + pgvector renvoie les morceaux les plus proches (distance cosinus) ;
3. on garde ceux dont le score dépasse min_score.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

from . import config
from .embeddings import embed_query

ETABLISSEMENTS = {"IIT", "ISB"}
MAX_TOP_K = 20

# score = similarité cosinus : proche de 1 = très proche du sens de la question.
# Remarque : le filtre WHERE s'applique après l'index HNSW ; avec peu de données c'est sans effet.
_SEARCH_SQL = """
SELECT c.id, c.document_id, c.etablissement, c.programme, c.titre_document, c.page,
       c.chunk_index, c.contenu,
       1 - (c.embedding <=> %(vec)s) AS score
FROM document_chunks c
JOIN documents d
  ON d.id = c.document_id
 AND c.document_version = d.indexed_version   -- seulement la version active
WHERE (%(etab)s::varchar IS NULL OR c.etablissement = %(etab)s)
  AND (%(prog)s::varchar IS NULL OR c.programme ILIKE %(prog)s)
ORDER BY c.embedding <=> %(vec)s
LIMIT %(k)s
"""


@dataclass
class SearchResult:
    chunk_id: int
    document_id: int
    etablissement: str
    programme: str | None
    titre_document: str
    page: int | None
    chunk_index: int
    contenu: str
    score: float

    def to_dict(self) -> dict:
        return asdict(self)


def get_connection(essais: int = 3, pause_s: float = 10.0) -> psycopg.Connection:
    """Ouvre une connexion PostgreSQL qui sait lire/écrire le type vector.

    SA-58 : quand le PC est très chargé (modèle d'IA en mémoire), la base peut mettre
    plus de 15 s à répondre. On réessaie alors (10 s, puis 20 s d'attente) avant d'abandonner.
    """
    for essai in range(1, essais + 1):
        try:
            conn = psycopg.connect(config.DATABASE_URL, connect_timeout=15)
            break
        except psycopg.OperationalError:
            if essai == essais:
                raise
            time.sleep(pause_s * essai)
    register_vector(conn)
    return conn


def search(
    question: str,
    top_k: int = 5,
    etablissement: str | None = None,
    programme: str | None = None,
    min_score: float = 0.0,
    conn: psycopg.Connection | None = None,
) -> list[SearchResult]:
    """Renvoie les top_k morceaux les plus pertinents pour la question.

    - etablissement : "IIT" ou "ISB" pour filtrer (None = les deux).
    - programme : "Licence", "Prépa", "Ingénierie"... (None = tous).
    - min_score : ignore les résultats trop faibles (valeur à régler en SA-58).
    - conn : connexion existante (sinon une connexion est ouverte puis fermée).
    """
    question = (question or "").strip()
    if not question:
        raise ValueError("La question est vide.")
    if not 1 <= top_k <= MAX_TOP_K:
        raise ValueError(f"top_k doit être entre 1 et {MAX_TOP_K}.")
    if etablissement is not None:
        etablissement = etablissement.strip().upper()
        if etablissement not in ETABLISSEMENTS:
            raise ValueError(f"etablissement doit être l'un de {sorted(ETABLISSEMENTS)}.")
    if programme is not None:
        programme = programme.strip() or None

    query_vec = np.asarray(embed_query(question), dtype=np.float32)

    own_conn = conn is None
    if own_conn:
        conn = get_connection()
    else:
        register_vector(conn)

    try:
        with conn.cursor() as cur:
            cur.execute(
                _SEARCH_SQL,
                {"vec": query_vec, "etab": etablissement, "prog": programme, "k": top_k},
            )
            rows = cur.fetchall()
    finally:
        if own_conn:
            conn.close()

    results = [
        SearchResult(
            chunk_id=row[0],
            document_id=row[1],
            etablissement=row[2],
            programme=row[3],
            titre_document=row[4],
            page=row[5],
            chunk_index=row[6],
            contenu=row[7],
            score=round(float(row[8]), 4),
        )
        for row in rows
    ]
    return [r for r in results if r.score >= min_score]
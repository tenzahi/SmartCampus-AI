"""Recherche dans la base documentaire, pour l'agent (SA-65).

Même logique que la recherche du rag-service (SA-53, SA-58) :
1. la question devient un vecteur avec bge-m3 (le même modèle que l'indexation de SA-44) ;
2. PostgreSQL + pgvector renvoie les morceaux les plus proches (distance cosinus) ;
3. seuls les morceaux de la version indexée de chaque document sont gardés (SA-47).

La recherche tourne dans le backend, sur la même base que les documents :
pas de service en plus à lancer pour que l'agent puisse s'en servir.
"""
from sqlalchemy import text

from app.services.embedding_service import generate_embedding

MAX_TOP_K = 10

# score = similarité cosinus : proche de 1 = très proche du sens de la question
_SEARCH_SQL = text(
    """
    SELECT c.titre_document, c.etablissement, c.programme, c.page, c.contenu,
           1 - (c.embedding <=> CAST(:vec AS vector)) AS score
    FROM document_chunks c
    JOIN documents d
      ON d.id = c.document_id
     AND c.document_version = d.indexed_version
    WHERE (CAST(:etab AS varchar) IS NULL OR c.etablissement = CAST(:etab AS varchar))
    ORDER BY c.embedding <=> CAST(:vec AS vector)
    LIMIT :k
    """
)


def vecteur_sql(vecteur: list[float]) -> str:
    """Écrit le vecteur au format texte de pgvector : « [0.1,0.2,...] »."""
    return "[" + ",".join(f"{float(x):.7f}" for x in vecteur) + "]"


def rechercher_passages(
    db,
    question: str,
    top_k: int = 4,
    etablissement: str | None = None,
    min_score: float = 0.0,
) -> list[dict]:
    """Renvoie les passages les plus proches de la question, du plus proche au moins proche.

    Peut lever ValueError (question vide), RuntimeError (Ollama indisponible)
    ou une erreur SQLAlchemy (base indisponible) : c'est à l'appelant de les gérer.
    """
    question = (question or "").strip()
    if not question:
        raise ValueError("La question est vide.")
    top_k = max(1, min(int(top_k), MAX_TOP_K))
    etab = etablissement.strip().upper() if etablissement and etablissement.strip() else None

    vec = vecteur_sql(generate_embedding(question))
    rows = db.execute(_SEARCH_SQL, {"vec": vec, "etab": etab, "k": top_k}).mappings().all()

    passages = []
    for row in rows:
        score = round(float(row["score"]), 4)
        if score >= min_score:
            passages.append({**dict(row), "score": score})
    return passages

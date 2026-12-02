"""Tout le RAG en une fonction : question -> recherche (SA-53) -> LLM (SA-54) -> réponse + sources.

C'est cette fonction que l'API (SA-55) appellera.
"""
import re

from .llm import est_sans_reponse, generer_reponse
from .search import search


def numeros_cites(reponse: str) -> set[int]:
    """Trouve les numéros de sources cités dans la réponse, par exemple [2] -> {2}."""
    return {int(n) for n in re.findall(r"\[(\d+)\]", reponse)}


def ask(
    question: str,
    top_k: int = 4,
    etablissement: str | None = None,
    programme: str | None = None,
    min_score: float = 0.0,
) -> dict:
    """Répond à la question du candidat et renvoie aussi les sources utilisées."""
    passages = search(
        question,
        top_k=top_k,
        etablissement=etablissement,
        programme=programme,
        min_score=min_score,
    )
    reponse = generer_reponse(question, passages)

    # Pas de réponse : on n'affiche pas de sources, elles ne prouvent rien.
    if est_sans_reponse(reponse):
        passages = []

    sources = [
        {
            "numero": i,
            "document": p.titre_document,
            "page": p.page,
            "etablissement": p.etablissement,
            "programme": p.programme,
            "score": p.score,
            "extrait": p.contenu[:200],
        }
        for i, p in enumerate(passages, start=1)
    ]

    # On garde seulement les sources citées par le LLM (s'il n'en cite aucune, on garde tout).
    cites = numeros_cites(reponse)
    if cites:
        sources = [s for s in sources if s["numero"] in cites]

    return {"question": question, "reponse": reponse, "sources": sources}
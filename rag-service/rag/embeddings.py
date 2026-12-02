"""Transformer un texte en vecteur avec bge-m3 (servi par Ollama).

IMPORTANT : Rim (SA-45) doit utiliser exactement le même modèle pour les documents.
"""
import requests

from . import config


class EmbeddingError(RuntimeError):
    """Erreur lors du calcul des embeddings (Ollama arrêté, modèle absent...)."""


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Renvoie un vecteur (liste de floats) pour chaque texte."""
    if not texts:
        return []

    url = f"{config.OLLAMA_URL}/api/embed"
    try:
        resp = requests.post(
            url, json={"model": config.EMBEDDING_MODEL, "input": texts}, timeout=120
        )
    except requests.ConnectionError as exc:
        raise EmbeddingError(
            f"Impossible de joindre Ollama sur {config.OLLAMA_URL}. "
            "Vérifie qu'Ollama est lancé, puis réessaie."
        ) from exc

    if not resp.ok:
        detail = resp.text[:300]
        hint = ""
        if resp.status_code == 404 or "not found" in detail.lower():
            hint = f" Lance d'abord : ollama pull {config.EMBEDDING_MODEL}"
        raise EmbeddingError(f"Ollama a répondu {resp.status_code} : {detail}.{hint}")

    embeddings = resp.json().get("embeddings")
    if not embeddings or len(embeddings) != len(texts):
        raise EmbeddingError("Réponse d'Ollama inattendue : pas le bon nombre de vecteurs.")

    for vec in embeddings:
        if len(vec) != config.EMBEDDING_DIM:
            raise EmbeddingError(
                f"Le modèle renvoie {len(vec)} dimensions au lieu de {config.EMBEDDING_DIM}. "
                "Vérifie EMBEDDING_MODEL et EMBEDDING_DIM dans .env."
            )
    return embeddings


def embed_query(question: str) -> list[float]:
    """Vecteur d'une seule question."""
    return embed_texts([question])[0]
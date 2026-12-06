
import requests

from app.core.config import settings


EMBEDDING_MODEL = "bge-m3"
EMBEDDING_DIMENSION = 1024


def generate_embedding(text: str) -> list[float]:
    """Génère un embedding avec BGE-M3 via Ollama."""

    if not text or not text.strip():
        raise ValueError("Le texte ne peut pas être vide.")

    url = f"{settings.ollama_base_url.rstrip('/')}/api/embed"

    try:
        response = requests.post(
            url,
            json={
                "model": EMBEDDING_MODEL,
                "input": text,
            },
            timeout=120,
        )
        response.raise_for_status()

        data = response.json()
        embeddings = data.get("embeddings")

        if not embeddings or not isinstance(embeddings, list):
            raise RuntimeError("Ollama n'a retourné aucun embedding.")

        embedding = embeddings[0]

        if len(embedding) != EMBEDDING_DIMENSION:
            raise ValueError(
                f"Dimension incorrecte : {len(embedding)} "
                f"au lieu de {EMBEDDING_DIMENSION}."
            )

        return embedding

    except requests.RequestException as exc:
        raise RuntimeError(
            f"Erreur de communication avec Ollama : {exc}"
        ) from exc


def generate_embeddings(texts: list[str]) -> list[list[float]]:
    """Génère les embeddings de plusieurs textes."""

    if not texts:
        return []

    return [generate_embedding(text) for text in texts]

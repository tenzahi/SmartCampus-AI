"""Client for the optional SA-83 RAG service."""
import logging
import math
import re
from dataclasses import dataclass, replace

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)
_CITATION = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True)
class Passage:
    numero: int
    document: str
    page: int | None
    etablissement: str
    programme: str | None
    score: float
    contenu: str
    document_id: int | None = None
    chunk_id: int | None = None


def rag_enabled() -> bool:
    return bool(settings.rag_service_url.strip())


def retrieve_passages(question: str, etablissement: str | None = None) -> list[Passage]:
    """Retrieve validated passages; invalid responses fall back to local search."""
    if not rag_enabled():
        logger.info("RAG service disabled: RAG_SERVICE_URL is empty")
        return []
    try:
        response = httpx.post(
            f"{settings.rag_service_url.rstrip('/')}/rag/search",
            json={
                "question": question[:500],
                "top_k": settings.rag_top_k,
                "min_score": settings.rag_min_score,
                "etablissement": etablissement,
            },
            timeout=settings.rag_timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        logger.exception(
            "RAG search failed; document search may use its local fallback"
        )
        return []

    if not isinstance(payload, dict):
        logger.warning("RAG returned a non-object response; using local document search")
        return []
    raw = payload.get("passages")
    if not isinstance(raw, list):
        logger.warning("RAG response has no valid passages list; using local document search")
        return []

    passages = []
    for index, item in enumerate(raw, start=1):
        required = {"document", "page", "etablissement", "programme", "score", "contenu"}
        if not isinstance(item, dict) or not required.issubset(item):
            logger.warning("RAG returned a malformed passage at position %s; using local search", index)
            return []

        document = item["document"]
        page = item["page"]
        etablissement_value = item["etablissement"]
        programme = item["programme"]
        score = item["score"]
        contenu = item["contenu"]
        document_id = item.get("document_id")
        chunk_id = item.get("chunk_id")
        try:
            score_value = float(score)
        except (OverflowError, TypeError, ValueError):
            logger.warning("RAG returned a malformed passage at position %s; using local search", index)
            return []
        if (
            not isinstance(document, str)
            or not document.strip()
            or (page is not None and (not isinstance(page, int) or isinstance(page, bool)))
            or not isinstance(etablissement_value, str)
            or not etablissement_value.strip()
            or (programme is not None and not isinstance(programme, str))
            or not isinstance(score, (int, float))
            or isinstance(score, bool)
            or not math.isfinite(score_value)
            or not isinstance(contenu, str)
            or not contenu.strip()
            or (document_id is not None and (not isinstance(document_id, int) or isinstance(document_id, bool)))
            or (chunk_id is not None and (not isinstance(chunk_id, int) or isinstance(chunk_id, bool)))
        ):
            logger.warning("RAG returned a malformed passage at position %s; using local search", index)
            return []

        passages.append(
            Passage(
                numero=index,
                document=document,
                page=page,
                etablissement=etablissement_value,
                programme=programme,
                score=score_value,
                contenu=contenu,
                document_id=document_id,
                chunk_id=chunk_id,
            )
        )
    return passages


def _passage_identity(passage: Passage) -> tuple:
    """Prefer stable database identifiers; use source and content otherwise."""
    if passage.chunk_id is not None:
        return (
            "chunk",
            passage.document_id,
            passage.chunk_id,
            passage.document,
            passage.page,
            passage.etablissement,
            passage.programme,
        )
    return (
        "passage",
        passage.document_id,
        passage.document,
        passage.page,
        passage.etablissement,
        passage.programme,
        passage.contenu.strip(),
    )


def merge_passages(
    collected: list[Passage] | None,
    incoming: list[Passage],
) -> tuple[list[Passage], list[Passage]]:
    """Append unique passages and return their stable, turn-wide citation numbers."""
    aggregate = list(collected or [])
    by_identity = {_passage_identity(passage): passage for passage in aggregate}
    selected = []
    for passage in incoming:
        identity = _passage_identity(passage)
        stored = by_identity.get(identity)
        if stored is None:
            stored = replace(passage, numero=len(aggregate) + 1)
            aggregate.append(stored)
            by_identity[identity] = stored
        selected.append(stored)
    return aggregate, selected


def sources_from_answer(answer: str, passages: list[Passage]) -> list[dict]:
    """Expose only passages explicitly cited in the final answer."""
    cited = {int(number) for number in _CITATION.findall(answer)}
    return [
        {
            "numero": passage.numero,
            "document": passage.document,
            "page": passage.page,
            "etablissement": passage.etablissement,
            "programme": passage.programme,
            "score": passage.score,
            "extrait": passage.contenu[:300],
        }
        for passage in passages
        if passage.numero in cited
    ]


def extract_clarification_questions(answer: str) -> list[str]:
    """Extract short question sentences actually present in the answer."""
    text = _CITATION.sub("", answer)
    parts = re.split(r"(?<=[.!?…])\s+|\n+", text)
    return [
        part.strip(" -*\t")
        for part in parts
        if part.strip().endswith("?") and len(part.strip()) > 3
    ][:3]

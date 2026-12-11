"""Transitions d'etat pures pour l'execution SA-49/SA-50.

Ce module ne fait aucune I/O. Il calcule les nouveaux ``IndexState`` a partir
des informations fournies par l'orchestrateur. Les decisions restent du ressort
de ``DocumentChangeDetector`` ; ces helpers ne declenchent pas d'indexation.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from .contracts import IndexState, IndexStateStatus, normalize_fingerprint
from .state import DEFAULT_RETRY_BACKOFF_SECONDS, compute_next_retry_at


def mark_running(
    document_id: int,
    *,
    previous: IndexState | None,
    source_fingerprint: str | None,
    now: datetime,
) -> IndexState:
    """Retourne l'etat ``RUNNING`` avant un appel a l'indexeur."""

    attempts = previous.attempts if previous is not None else 0
    return IndexState(
        document_id=document_id,
        status=IndexStateStatus.RUNNING,
        source_fingerprint=normalize_fingerprint(source_fingerprint)
        or (previous.source_fingerprint if previous else None),
        indexed_fingerprint=previous.indexed_fingerprint if previous else None,
        chunk_count=previous.chunk_count if previous else 0,
        attempts=attempts + 1,
        last_error=None,
        next_retry_at=None,
        updated_at=now,
        indexed_at=previous.indexed_at if previous else None,
    )


def mark_indexed(
    document_id: int,
    *,
    previous: IndexState | None,
    source_fingerprint: str | None,
    indexed_fingerprint: str | None,
    chunk_count: int,
    now: datetime,
) -> IndexState:
    """Retourne l'etat ``INDEXED`` apres une indexation verifiee."""

    return IndexState(
        document_id=document_id,
        status=IndexStateStatus.INDEXED,
        source_fingerprint=normalize_fingerprint(source_fingerprint)
        or (previous.source_fingerprint if previous else None),
        indexed_fingerprint=normalize_fingerprint(indexed_fingerprint),
        chunk_count=chunk_count,
        attempts=0,
        last_error=None,
        next_retry_at=None,
        updated_at=now,
        indexed_at=now,
    )


def mark_retry(
    document_id: int,
    *,
    previous: IndexState | None,
    source_fingerprint: str | None,
    error: str,
    now: datetime,
    backoff: Sequence[int] = DEFAULT_RETRY_BACKOFF_SECONDS,
) -> IndexState:
    """Retourne un etat ``RETRY`` apres un echec recuperable."""

    attempts = previous.attempts if previous is not None else 1
    return IndexState(
        document_id=document_id,
        status=IndexStateStatus.RETRY,
        source_fingerprint=normalize_fingerprint(source_fingerprint)
        or (previous.source_fingerprint if previous else None),
        indexed_fingerprint=previous.indexed_fingerprint if previous else None,
        chunk_count=previous.chunk_count if previous else 0,
        attempts=attempts,
        last_error=_normalize_error(error),
        next_retry_at=compute_next_retry_at(now, attempts, backoff),
        updated_at=now,
        indexed_at=previous.indexed_at if previous else None,
    )


def mark_failed(
    document_id: int,
    *,
    previous: IndexState | None,
    source_fingerprint: str | None,
    error: str,
    now: datetime,
) -> IndexState:
    """Retourne un etat ``FAILED`` quand la reprise automatique est epuisee."""

    attempts = previous.attempts if previous is not None else 1
    return IndexState(
        document_id=document_id,
        status=IndexStateStatus.FAILED,
        source_fingerprint=normalize_fingerprint(source_fingerprint)
        or (previous.source_fingerprint if previous else None),
        indexed_fingerprint=previous.indexed_fingerprint if previous else None,
        chunk_count=previous.chunk_count if previous else 0,
        attempts=attempts,
        last_error=_normalize_error(error),
        next_retry_at=None,
        updated_at=now,
        indexed_at=previous.indexed_at if previous else None,
    )


def mark_inconsistent(
    document_id: int,
    *,
    previous: IndexState | None,
    source_fingerprint: str | None,
    indexed_fingerprint: str | None = None,
    chunk_count: int | None = None,
    error: str,
    now: datetime,
    backoff: Sequence[int] = DEFAULT_RETRY_BACKOFF_SECONDS,
    max_attempts: int | None = None,
    consume_attempt: bool = False,
) -> IndexState:
    """Retourne `INCONSISTENT` ou `FAILED` selon les tentatives restantes.

    `consume_attempt` permet de compter une tentative de verification
    (chemin VERIFY conservateur) sans confondre avec le chemin INDEX ou
    `mark_running` a deja incremente `attempts`. Par defaut `False`
    pour conserver le comportement existant.
    """

    base_attempts = previous.attempts if previous is not None else 0
    attempts = base_attempts + (1 if consume_attempt else 0)
    status = IndexStateStatus.INCONSISTENT
    next_retry_at = compute_next_retry_at(now, max(attempts, 1), backoff)
    if max_attempts is not None and attempts >= max_attempts:
        status = IndexStateStatus.FAILED
        next_retry_at = None

    return IndexState(
        document_id=document_id,
        status=status,
        source_fingerprint=normalize_fingerprint(source_fingerprint)
        or (previous.source_fingerprint if previous else None),
        indexed_fingerprint=normalize_fingerprint(indexed_fingerprint)
        or (previous.indexed_fingerprint if previous else None),
        chunk_count=(
            chunk_count
            if chunk_count is not None
            else (previous.chunk_count if previous else 0)
        ),
        attempts=attempts,
        last_error=_normalize_error(error),
        next_retry_at=next_retry_at,
        updated_at=now,
        indexed_at=previous.indexed_at if previous else None,
    )


def _normalize_error(error: str) -> str:
    message = str(error).strip()
    return message or "erreur inconnue"


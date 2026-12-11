"""Stockage d'état et utilitaires de reprise pour SA-47.

Les implémentations de ce module sont **en mémoire** et destinées aux tests
et au développement. La décision 10 interdit de considérer Redis seul comme
une garantie durable de synchronisation : avant la mise en production, une
implémentation durable (table dédiée fournie par l'équipe) devra remplacer
``InMemoryIndexStateStore``.

Ce module ne crée aucune table et ne suppose aucune colonne supplémentaire
dans ``documents`` ou ``document_chunks``.
"""

from __future__ import annotations

import copy
import threading
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta

from .contracts import IndexState, IndexStateStatus, utcnow

# Backoff par défaut après un échec : 30 s, 2 min, 10 min.
DEFAULT_RETRY_BACKOFF_SECONDS: tuple[int, ...] = (30, 120, 600)


class InMemoryIndexStateStore:
    """Store d'état thread-safe réservé aux tests et au développement.

    Les objets renvoyés sont des copies : un appelant ne peut pas modifier
    l'état stocké par effet de bord.
    """

    def __init__(self, states: Iterable[IndexState] | None = None) -> None:
        self._lock = threading.RLock()
        self._states: dict[int, IndexState] = {}
        for state in states or ():
            self._states[state.document_id] = copy.deepcopy(state)

    def get(self, document_id: int) -> IndexState | None:
        with self._lock:
            state = self._states.get(document_id)
            return copy.deepcopy(state) if state is not None else None

    def save(self, state: IndexState) -> None:
        with self._lock:
            self._states[state.document_id] = copy.deepcopy(state)

    def delete(self, document_id: int) -> None:
        with self._lock:
            self._states.pop(document_id, None)

    def known_document_ids(self) -> set[int]:
        with self._lock:
            return set(self._states)

    def snapshot(self) -> dict[int, IndexState]:
        """Retourne une copie de tous les états connus."""

        with self._lock:
            return copy.deepcopy(self._states)

    def clear(self) -> None:
        with self._lock:
            self._states.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._states)


def pending_state(
    document_id: int,
    source_fingerprint: str | None = None,
) -> IndexState:
    """Construit un état initial ``PENDING`` pour un document."""

    return IndexState(
        document_id=document_id,
        status=IndexStateStatus.PENDING,
        source_fingerprint=source_fingerprint,
    )


def next_retry_delay_seconds(
    attempts: int,
    backoff: Sequence[int] = DEFAULT_RETRY_BACKOFF_SECONDS,
) -> int:
    """Retourne le délai avant la prochaine tentative.

    ``attempts`` est le nombre de tentatives **déjà** effectuées. Le dernier
    délai du backoff est répété si le nombre de tentatives le dépasse.
    """

    if attempts < 0:
        raise ValueError("attempts ne peut pas être négatif.")
    if not backoff:
        return 0
    for delay in backoff:
        if delay < 0:
            raise ValueError("un délai de backoff ne peut pas être négatif.")
    index = min(max(attempts - 1, 0), len(backoff) - 1)
    return backoff[index]


def compute_next_retry_at(
    now: datetime,
    attempts: int,
    backoff: Sequence[int] = DEFAULT_RETRY_BACKOFF_SECONDS,
) -> datetime:
    """Calcule l'échéance de la prochaine tentative après un échec."""

    return now + timedelta(seconds=next_retry_delay_seconds(attempts, backoff))


def next_retry_at_from_now(
    attempts: int,
    backoff: Sequence[int] = DEFAULT_RETRY_BACKOFF_SECONDS,
) -> datetime:
    """Comme :func:`compute_next_retry_at`, avec l'horloge UTC courante."""

    return compute_next_retry_at(utcnow(), attempts, backoff)

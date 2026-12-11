"""Tests unitaires du store d'état et du backoff SA-47."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.services.document_indexing import (
    InMemoryIndexStateStore,
    IndexState,
    IndexStateStatus,
    compute_next_retry_at,
    next_retry_delay_seconds,
    pending_state,
)

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


def state(document_id: int) -> IndexState:
    return IndexState(
        document_id=document_id,
        status=IndexStateStatus.INDEXED,
        source_fingerprint=f"source-{document_id}",
        indexed_fingerprint=f"index-{document_id}",
        chunk_count=2,
    )


def test_store_roundtrip() -> None:
    store = InMemoryIndexStateStore()
    store.save(state(1))

    loaded = store.get(1)

    assert loaded is not None
    assert loaded.document_id == 1
    assert loaded.status is IndexStateStatus.INDEXED
    assert store.known_document_ids() == {1}
    assert len(store) == 1


def test_store_returns_copies() -> None:
    store = InMemoryIndexStateStore([state(1)])

    loaded = store.get(1)
    assert loaded is not None
    loaded.status = IndexStateStatus.FAILED
    loaded.attempts = 99

    reloaded = store.get(1)
    assert reloaded is not None
    assert reloaded.status is IndexStateStatus.INDEXED
    assert reloaded.attempts == 0


def test_store_saves_copies() -> None:
    store = InMemoryIndexStateStore()
    original = state(1)

    store.save(original)
    original.status = IndexStateStatus.FAILED

    loaded = store.get(1)
    assert loaded is not None
    assert loaded.status is IndexStateStatus.INDEXED


def test_store_delete_and_clear() -> None:
    store = InMemoryIndexStateStore([state(1), state(2)])

    store.delete(1)
    assert store.get(1) is None
    assert store.known_document_ids() == {2}

    store.clear()
    assert store.known_document_ids() == set()
    assert len(store) == 0


def test_store_snapshot_is_independent() -> None:
    store = InMemoryIndexStateStore([state(1)])

    snapshot = store.snapshot()
    snapshot[1].status = IndexStateStatus.FAILED

    loaded = store.get(1)
    assert loaded is not None
    assert loaded.status is IndexStateStatus.INDEXED


def test_pending_state_factory() -> None:
    created = pending_state(7, "source-v1")

    assert created.document_id == 7
    assert created.status is IndexStateStatus.PENDING
    assert created.source_fingerprint == "source-v1"
    assert created.attempts == 0
    assert created.indexed_fingerprint is None


def test_retry_backoff_progression_and_clamp() -> None:
    backoff = (30, 120, 600)

    assert next_retry_delay_seconds(1, backoff) == 30
    assert next_retry_delay_seconds(2, backoff) == 120
    assert next_retry_delay_seconds(3, backoff) == 600
    assert next_retry_delay_seconds(4, backoff) == 600
    assert next_retry_delay_seconds(10, backoff) == 600


def test_retry_backoff_edge_cases() -> None:
    assert next_retry_delay_seconds(1, ()) == 0
    with pytest.raises(ValueError):
        next_retry_delay_seconds(-1)
    with pytest.raises(ValueError):
        next_retry_delay_seconds(1, (30, -1))


def test_compute_next_retry_at() -> None:
    assert compute_next_retry_at(NOW, 2, (30, 120)) == NOW + timedelta(
        seconds=120
    )

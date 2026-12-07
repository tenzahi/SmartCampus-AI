"""Tests unitaires SA-48 — détection des changements.

Aucune base de données, aucun Redis, aucune fonction ``index_document`` :
toutes les dépendances sont simulées.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.services.document_indexing import (
    ChangeKind,
    ChunkStats,
    DocumentChangeDetector,
    DocumentSnapshot,
    InMemoryIndexStateStore,
    IndexAction,
    IndexState,
    IndexStateStatus,
    pending_state,
)

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


def clock() -> datetime:
    return NOW


def chunk_stats(
    document_id: int,
    *,
    count: int = 2,
    fingerprint: str | None = "index-v1",
    null_content_hashes: int = 0,
) -> ChunkStats:
    return ChunkStats(
        document_id=document_id,
        chunk_count=count,
        distinct_chunk_indexes=count,
        null_content_hash_count=null_content_hashes,
        indexed_fingerprint=fingerprint,
    )


def empty_stats(document_id: int) -> ChunkStats:
    return ChunkStats(
        document_id=document_id,
        chunk_count=0,
        distinct_chunk_indexes=0,
    )


class FakeSnapshotSource:
    def __init__(
        self,
        snapshots: dict[int, DocumentSnapshot] | None = None,
    ) -> None:
        self.snapshots = dict(snapshots or {})
        self.calls: list[int] = []

    def get_snapshot(self, document_id: int) -> DocumentSnapshot | None:
        self.calls.append(document_id)
        return self.snapshots.get(document_id)

    def list_document_ids(
        self,
        after_id: int = 0,
        limit: int = 100,
    ) -> list[int]:
        ids = sorted(
            document_id
            for document_id in self.snapshots
            if document_id > after_id
        )
        return ids[:limit]


class FakeChunkInspector:
    def __init__(self, stats: dict[int, ChunkStats] | None = None) -> None:
        self.stats = dict(stats or {})
        self.calls: list[int] = []

    def inspect(self, document_id: int) -> ChunkStats:
        self.calls.append(document_id)
        return self.stats.get(document_id, empty_stats(document_id))


def make_detector(
    *,
    snapshots: dict[int, DocumentSnapshot] | None = None,
    stats: dict[int, ChunkStats] | None = None,
    states: list[IndexState] | None = None,
    max_attempts: int = 3,
    verify_indexed_chunks: bool = False,
) -> tuple[
    DocumentChangeDetector,
    FakeSnapshotSource,
    FakeChunkInspector,
    InMemoryIndexStateStore,
]:
    source = FakeSnapshotSource(snapshots)
    inspector = FakeChunkInspector(stats)
    store = InMemoryIndexStateStore(states)
    detector = DocumentChangeDetector(
        snapshots=source,
        chunks=inspector,
        states=store,
        max_attempts=max_attempts,
        running_stale_after_seconds=3600,
        verify_indexed_chunks=verify_indexed_chunks,
        clock=clock,
    )
    return detector, source, inspector, store


def snapshot(
    document_id: int,
    fingerprint: str | None = "source-v1",
) -> DocumentSnapshot:
    return DocumentSnapshot(
        document_id=document_id,
        source_fingerprint=fingerprint,
    )


def indexed_state(
    document_id: int,
    *,
    source_fingerprint: str | None = "source-v1",
    indexed_fingerprint: str | None = "index-v1",
    chunk_count: int = 2,
) -> IndexState:
    return IndexState(
        document_id=document_id,
        status=IndexStateStatus.INDEXED,
        source_fingerprint=source_fingerprint,
        indexed_fingerprint=indexed_fingerprint,
        chunk_count=chunk_count,
    )


# ---------------------------------------------------------------------------
# Absence et suppression
# ---------------------------------------------------------------------------
def test_absent_document_without_state_is_noop() -> None:
    detector, _, _, _ = make_detector()

    decision = detector.detect(1)

    assert decision.change is ChangeKind.NONE
    assert decision.action is IndexAction.NONE


def test_absent_document_with_state_is_deleted() -> None:
    detector, _, _, _ = make_detector(states=[indexed_state(1)])

    decision = detector.detect(1)

    assert decision.change is ChangeKind.DELETED
    assert decision.action is IndexAction.DELETE_STATE


def test_soft_delete_is_not_supported_by_the_contract() -> None:
    # Seule la suppression physique (ON DELETE CASCADE) est gérée. La
    # suppression logique exigerait une désindexation explicite non validée
    # par Rim : le champ ne doit donc pas réapparaître dans le contrat.
    with pytest.raises(TypeError):
        DocumentSnapshot(document_id=1, is_deleted=True)


def test_absent_document_with_deleted_state_is_noop() -> None:
    state = IndexState(
        document_id=1,
        status=IndexStateStatus.DELETED,
    )
    detector, _, _, _ = make_detector(states=[state])

    decision = detector.detect(1)

    assert decision.change is ChangeKind.NONE
    assert decision.action is IndexAction.NONE


# ---------------------------------------------------------------------------
# Premier indexage / réconciliation
# ---------------------------------------------------------------------------
def test_document_without_state_or_chunks_is_new() -> None:
    detector, _, inspector, _ = make_detector(
        snapshots={1: snapshot(1)},
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.NEW
    assert decision.action is IndexAction.INDEX
    assert inspector.calls == [1]


def test_document_with_chunks_but_no_state_is_reconciled() -> None:
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1)},
        stats={1: chunk_stats(1)},
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.RECONCILE
    assert decision.action is IndexAction.VERIFY


def test_recreated_document_after_deleted_state_is_new() -> None:
    state = IndexState(
        document_id=1,
        status=IndexStateStatus.DELETED,
    )
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1)},
        states=[state],
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.NEW
    assert decision.action is IndexAction.INDEX


def test_initial_pending_state_is_indexed() -> None:
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1)},
        states=[pending_state(1, "source-v1")],
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.NEW
    assert decision.action is IndexAction.INDEX


# ---------------------------------------------------------------------------
# Documents déjà indexés
# ---------------------------------------------------------------------------
def test_same_source_fingerprint_is_unchanged_without_inspection() -> None:
    detector, _, inspector, _ = make_detector(
        snapshots={1: snapshot(1, "source-v1")},
        states=[indexed_state(1)],
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.UNCHANGED
    assert decision.action is IndexAction.NONE
    assert inspector.calls == []


def test_different_source_fingerprint_is_modified() -> None:
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1, "source-v2")},
        states=[indexed_state(1, source_fingerprint="source-v1")],
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.MODIFIED
    assert decision.action is IndexAction.INDEX


def test_missing_source_fingerprint_with_same_chunks_is_unchanged() -> None:
    detector, _, inspector, _ = make_detector(
        snapshots={1: snapshot(1, None)},
        stats={1: chunk_stats(1)},
        states=[indexed_state(1)],
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.UNCHANGED
    assert decision.action is IndexAction.NONE
    assert inspector.calls == [1]


def test_missing_source_fingerprint_with_changed_chunks_is_modified() -> None:
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1, None)},
        stats={1: chunk_stats(1, fingerprint="index-v2")},
        states=[indexed_state(1, indexed_fingerprint="index-v1")],
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.MODIFIED
    assert decision.action is IndexAction.INDEX


def test_missing_source_fingerprint_with_empty_index_is_modified() -> None:
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1, None)},
        stats={1: empty_stats(1)},
        states=[indexed_state(1)],
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.MODIFIED
    assert decision.action is IndexAction.INDEX


def test_missing_indexed_fingerprint_is_reconciled() -> None:
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1, None)},
        stats={1: chunk_stats(1)},
        states=[indexed_state(1, indexed_fingerprint=None)],
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.RECONCILE
    assert decision.action is IndexAction.VERIFY


def test_known_source_fingerprint_absent_from_state_is_reconciled() -> None:
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1, "source-v2")},
        stats={1: chunk_stats(1)},
        states=[indexed_state(1, source_fingerprint=None)],
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.RECONCILE
    assert decision.action is IndexAction.VERIFY


def test_verify_indexed_chunks_detects_wiped_index() -> None:
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1, "source-v1")},
        stats={1: empty_stats(1)},
        states=[indexed_state(1)],
        verify_indexed_chunks=True,
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.MODIFIED
    assert decision.action is IndexAction.INDEX


# ---------------------------------------------------------------------------
# Retries et exécutions interrompues
# ---------------------------------------------------------------------------
def test_retry_before_due_waits() -> None:
    state = IndexState(
        document_id=1,
        status=IndexStateStatus.RETRY,
        attempts=1,
        next_retry_at=NOW + timedelta(seconds=30),
    )
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1)},
        states=[state],
    )

    decision = detector.detect(1)

    assert decision.action is IndexAction.WAIT
    assert decision.is_waiting


def test_retry_due_indexes() -> None:
    state = IndexState(
        document_id=1,
        status=IndexStateStatus.RETRY,
        attempts=1,
        next_retry_at=NOW - timedelta(seconds=1),
    )
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1)},
        states=[state],
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.RETRY
    assert decision.action is IndexAction.INDEX


def test_failed_at_max_attempts_is_blocked() -> None:
    state = IndexState(
        document_id=1,
        status=IndexStateStatus.FAILED,
        attempts=3,
        last_error="timeout",
    )
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1)},
        states=[state],
        max_attempts=3,
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.BLOCKED
    assert decision.action is IndexAction.BLOCKED
    assert decision.is_blocked


def test_running_state_that_is_fresh_waits() -> None:
    state = IndexState(
        document_id=1,
        status=IndexStateStatus.RUNNING,
        updated_at=NOW - timedelta(seconds=30),
    )
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1)},
        states=[state],
    )

    decision = detector.detect(1)

    assert decision.action is IndexAction.WAIT


def test_running_state_that_is_stale_retries() -> None:
    state = IndexState(
        document_id=1,
        status=IndexStateStatus.RUNNING,
        updated_at=NOW - timedelta(hours=2),
    )
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1)},
        states=[state],
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.RETRY
    assert decision.action is IndexAction.INDEX


def test_stale_running_state_at_max_attempts_is_blocked() -> None:
    # Une exécution interrompue ne doit pas contourner le plafond global :
    # sans cette garde, mark_running créerait une tentative supplémentaire.
    state = IndexState(
        document_id=1,
        status=IndexStateStatus.RUNNING,
        attempts=3,
        updated_at=NOW - timedelta(hours=2),
    )
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1)},
        states=[state],
        max_attempts=3,
    )

    decision = detector.detect(1)

    assert decision.change is ChangeKind.BLOCKED
    assert decision.action is IndexAction.BLOCKED
    assert decision.is_blocked


# ---------------------------------------------------------------------------
# Pagination, états orphelins et plan
# ---------------------------------------------------------------------------
def test_detect_all_uses_source_pagination() -> None:
    source = {
        1: snapshot(1),
        2: snapshot(2),
        3: snapshot(3),
    }
    detector, _, _, _ = make_detector(snapshots=source)

    first_page = detector.detect_all(limit=2)
    second_page = detector.detect_all(after_id=2, limit=2)

    assert [decision.document_id for decision in first_page] == [1, 2]
    assert [decision.document_id for decision in second_page] == [3]


def test_detect_deleted_states_reports_orphans_only() -> None:
    detector, _, _, _ = make_detector(
        states=[
            indexed_state(1),
            indexed_state(2),
            IndexState(document_id=3, status=IndexStateStatus.DELETED),
        ],
    )

    decisions = detector.detect_deleted_states({1, 3})

    assert [decision.document_id for decision in decisions] == [2]
    assert decisions[0].change is ChangeKind.DELETED
    assert decisions[0].action is IndexAction.DELETE_STATE


def test_plan_wraps_the_decision() -> None:
    detector, _, _, _ = make_detector(
        snapshots={1: snapshot(1, "source-v2")},
        states=[indexed_state(1, source_fingerprint="source-v1")],
    )

    plan = detector.plan(1)

    assert plan.document_id == 1
    assert plan.action is IndexAction.INDEX
    assert plan.decision.change is ChangeKind.MODIFIED


def test_invalid_document_id_is_rejected() -> None:
    detector, _, _, _ = make_detector()

    with pytest.raises(ValueError):
        detector.detect(0)


def test_max_attempts_must_be_positive() -> None:
    with pytest.raises(ValueError):
        DocumentChangeDetector(
            snapshots=FakeSnapshotSource(),
            chunks=FakeChunkInspector(),
            states=InMemoryIndexStateStore(),
            max_attempts=0,
        )

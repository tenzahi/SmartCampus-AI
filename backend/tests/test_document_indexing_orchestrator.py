"""Tests unitaires SA-49/SA-50 - orchestrateur d'indexation (fakes uniquement).

Ces tests ne touchent ni PostgreSQL, ni Redis, ni Ollama, ni aucun modele Rim.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.services.document_indexing import (
    ChangeDecision,
    ChangeEvent,
    ChangeKind,
    ChunkStats,
    DocumentChangeDetector,
    DocumentIndexingOrchestrator,
    DocumentSnapshot,
    InMemoryDocumentLock,
    InMemoryIndexStateStore,
    IndexAction,
    IndexState,
    IndexStateStatus,
    pending_state,
)

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


def clock() -> datetime:
    return NOW


class FakeSnapshotSource:
    def __init__(self, snapshots: dict[int, DocumentSnapshot] | None = None) -> None:
        self.snapshots = dict(snapshots or {})

    def get_snapshot(self, document_id: int) -> DocumentSnapshot | None:
        return self.snapshots.get(document_id)

    def list_document_ids(self, after_id: int = 0, limit: int = 100) -> list[int]:
        ids = sorted(doc_id for doc_id in self.snapshots if doc_id > after_id)
        return ids[:limit]


class FlakySnapshotSource(FakeSnapshotSource):
    def __init__(
        self,
        snapshots: dict[int, DocumentSnapshot] | None = None,
        *,
        none_after: int = 99,
        fail_after: int = 99,
    ) -> None:
        super().__init__(snapshots)
        self.none_after = none_after
        self.fail_after = fail_after
        self.calls = 0

    def get_snapshot(self, document_id: int) -> DocumentSnapshot | None:
        self.calls += 1
        if self.calls > self.fail_after:
            raise RuntimeError("snapshot store down")
        if self.calls > self.none_after:
            return None
        return super().get_snapshot(document_id)


class SequenceFingerprintSource(FakeSnapshotSource):
    """Renvoie une empreinte source différente à chaque lecture."""

    def __init__(self, fingerprints: list[str | None]) -> None:
        super().__init__()
        self._fingerprints = list(fingerprints)
        self.calls = 0

    def get_snapshot(self, document_id: int) -> DocumentSnapshot | None:
        index = min(self.calls, len(self._fingerprints) - 1)
        self.calls += 1
        fingerprint = self._fingerprints[index]
        if fingerprint is None:
            return None
        return snapshot(document_id, fingerprint)


class FakeChunkInspector:
    def __init__(self, stats: dict[int, ChunkStats] | None = None) -> None:
        self.stats = dict(stats or {})
        self.calls: list[int] = []

    def inspect(self, document_id: int) -> ChunkStats:
        self.calls.append(document_id)
        return self.stats.get(
            document_id,
            ChunkStats(document_id=document_id, chunk_count=0, distinct_chunk_indexes=0),
        )


class ExplodingChunkInspector(FakeChunkInspector):
    def inspect(self, document_id: int) -> ChunkStats:
        self.calls.append(document_id)
        raise RuntimeError("inspect failed")


class FakeIndexer:
    def __init__(self, *, fail_times: int = 0, error: Exception | None = None) -> None:
        self.fail_times = fail_times
        self.error = error or RuntimeError("boom")
        self.calls: list[int] = []

    def index_document(self, document_id: int) -> None:
        self.calls.append(document_id)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise self.error


class FlakyLock(InMemoryDocumentLock):
    def __init__(self, *, fail_release: bool = False) -> None:
        super().__init__()
        self.fail_release = fail_release

    def release(self, document_id: int) -> None:
        super().release(document_id)
        if self.fail_release:
            raise RuntimeError("release failed")


class FlakyStateStore(InMemoryIndexStateStore):
    def __init__(self, states=None, *, fail_save: bool = False, fail_delete: bool = False):
        super().__init__(states)
        self.fail_save = fail_save
        self.fail_delete = fail_delete
        self.save_calls = 0

    def save(self, state: IndexState) -> None:
        self.save_calls += 1
        if self.fail_save:
            raise RuntimeError("store save failed")
        super().save(state)

    def delete(self, document_id: int) -> None:
        if self.fail_delete:
            raise RuntimeError("store delete failed")
        super().delete(document_id)


def snapshot(document_id: int, fingerprint: str | None = "source-v1") -> DocumentSnapshot:
    return DocumentSnapshot(document_id=document_id, source_fingerprint=fingerprint)


def good_stats(document_id: int, *, fingerprint: str = "index-v1", count: int = 2) -> ChunkStats:
    return ChunkStats(
        document_id=document_id,
        chunk_count=count,
        distinct_chunk_indexes=count,
        null_content_hash_count=0,
        null_embedding_count=0,
        min_embedding_dimension=1024,
        max_embedding_dimension=1024,
        indexed_fingerprint=fingerprint,
    )


def bad_stats(document_id: int) -> ChunkStats:
    return ChunkStats(
        document_id=document_id,
        chunk_count=2,
        distinct_chunk_indexes=2,
        null_embedding_count=1,
        min_embedding_dimension=1024,
        max_embedding_dimension=1024,
        indexed_fingerprint="bad-index",
    )


def make_orchestrator(
    *,
    snapshots=None,
    stats=None,
    states=None,
    indexer: FakeIndexer | None = None,
    lock: InMemoryDocumentLock | None = None,
    max_attempts: int = 3,
    source: FakeSnapshotSource | None = None,
    inspector: FakeChunkInspector | None = None,
    store: InMemoryIndexStateStore | None = None,
):
    source = source or FakeSnapshotSource(snapshots)
    inspector = inspector or FakeChunkInspector(stats)
    store = store or InMemoryIndexStateStore(states)
    idx = indexer or FakeIndexer()
    lk = lock or InMemoryDocumentLock()
    detector = DocumentChangeDetector(
        snapshots=source,
        chunks=inspector,
        states=store,
        max_attempts=max_attempts,
        clock=clock,
    )
    orchestrator = DocumentIndexingOrchestrator(
        snapshots=source,
        chunks=inspector,
        states=store,
        indexer=idx,
        lock=lk,
        detector=detector,
        clock=clock,
        max_attempts=max_attempts,
    )
    return orchestrator, source, inspector, store, idx, lk


# INDEX / deletion guards

def test_index_success_marks_indexed_and_calls_indexer() -> None:
    orchestrator, _, _, store, indexer, lock = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        stats={1: good_stats(1, fingerprint="index-v1")},
        states=[pending_state(1, "source-v1")],
    )
    result = orchestrator.process_document(1)
    assert result.outcome == "indexed"
    assert indexer.calls == [1]
    state = store.get(1)
    assert state is not None and state.status is IndexStateStatus.INDEXED
    assert lock.is_held(1) is False


def test_snapshot_missing_after_lock_deletes_state_without_indexing() -> None:
    source = FlakySnapshotSource({1: snapshot(1)}, none_after=1)  # detect ok, recheck after lock => None
    inspector = FakeChunkInspector({1: good_stats(1)})
    store = InMemoryIndexStateStore([pending_state(1, "source-v1")])
    indexer = FakeIndexer()
    lock = InMemoryDocumentLock()
    detector = DocumentChangeDetector(snapshots=source, chunks=inspector, states=store, clock=clock)
    orchestrator = DocumentIndexingOrchestrator(
        snapshots=source, chunks=inspector, states=store, indexer=indexer, lock=lock, detector=detector, clock=clock
    )

    result = orchestrator.process_document(1)

    assert result.outcome == "deleted_state"
    assert indexer.calls == []
    assert store.get(1) is None
    assert lock.is_held(1) is False


def test_verify_deleted_after_detection_deletes_state_without_reconciling() -> None:
    # Le document disparaît entre la détection (VERIFY) et l'exécution :
    # VERIFY ne doit pas marquer INDEXED un document physiquement supprimé.
    source = FlakySnapshotSource({1: snapshot(1, "source-v1")}, none_after=1)
    inspector = FakeChunkInspector({1: good_stats(1, fingerprint="index-v1")})
    store = InMemoryIndexStateStore(
        [
            IndexState(
                document_id=1,
                status=IndexStateStatus.INDEXED,
                source_fingerprint=None,
                indexed_fingerprint=None,
                chunk_count=0,
            )
        ]
    )
    indexer = FakeIndexer()
    lock = InMemoryDocumentLock()
    detector = DocumentChangeDetector(snapshots=source, chunks=inspector, states=store, clock=clock)
    orchestrator = DocumentIndexingOrchestrator(
        snapshots=source, chunks=inspector, states=store, indexer=indexer, lock=lock, detector=detector, clock=clock
    )

    result = orchestrator.process_document(1)

    assert result.action is IndexAction.DELETE_STATE
    assert result.outcome == "deleted_state"
    assert indexer.calls == []
    assert store.get(1) is None
    assert lock.is_held(1) is False


def test_index_failure_schedules_retry() -> None:
    orchestrator, _, _, store, _, _ = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        states=[pending_state(1, "source-v1")],
        indexer=FakeIndexer(fail_times=1, error=RuntimeError("ollama down")),
        max_attempts=3,
    )
    result = orchestrator.process_document(1)
    assert result.outcome == "retry_scheduled"
    state = store.get(1)
    assert state is not None
    assert state.status is IndexStateStatus.RETRY
    assert state.attempts == 1
    assert state.next_retry_at == NOW + timedelta(seconds=30)


def test_locked_document_is_not_indexed() -> None:
    lock = InMemoryDocumentLock()
    assert lock.acquire(1) is True
    orchestrator, _, _, store, indexer, _ = make_orchestrator(
        snapshots={1: snapshot(1)}, states=[pending_state(1, "source-v1")], indexer=FakeIndexer(), lock=lock
    )
    result = orchestrator.process_document(1)
    assert result.outcome == "locked"
    assert indexer.calls == []
    assert store.get(1).status is IndexStateStatus.PENDING
    lock.release(1)


def test_locked_document_does_not_block_another_document() -> None:
    lock = InMemoryDocumentLock()
    assert lock.acquire(1) is True
    orchestrator, _, _, store, indexer, _ = make_orchestrator(
        snapshots={1: snapshot(1), 2: snapshot(2)},
        stats={1: good_stats(1), 2: good_stats(2)},
        states=[pending_state(1, "source-v1"), pending_state(2, "source-v1")],
        indexer=FakeIndexer(),
        lock=lock,
    )

    first = orchestrator.process_document(1)
    second = orchestrator.process_document(2)

    assert first.outcome == "locked"
    assert second.outcome == "indexed"
    assert indexer.calls == [2]
    assert lock.is_held(1) is True
    assert lock.is_held(2) is False
    assert store.get(2).status is IndexStateStatus.INDEXED
    lock.release(1)


# Exceptions

def test_store_save_exception_propagates_and_releases_lock() -> None:
    store = FlakyStateStore([pending_state(1, "source-v1")], fail_save=True)
    lock = InMemoryDocumentLock()
    orchestrator, _, _, _, indexer, _ = make_orchestrator(
        snapshots={1: snapshot(1)}, stats={1: good_stats(1)}, store=store, indexer=FakeIndexer(), lock=lock
    )

    with pytest.raises(RuntimeError, match="store save failed"):
        orchestrator.process_document(1)

    assert indexer.calls == []
    assert lock.is_held(1) is False


def test_store_delete_exception_propagates_and_releases_lock() -> None:
    store = FlakyStateStore([IndexState(document_id=1, status=IndexStateStatus.INDEXED)], fail_delete=True)
    lock = InMemoryDocumentLock()
    orchestrator, _, _, _, indexer, _ = make_orchestrator(snapshots={}, store=store, lock=lock)

    with pytest.raises(RuntimeError, match="store delete failed"):
        orchestrator.process_document(1)

    assert indexer.calls == []
    assert lock.is_held(1) is False


def test_inspect_exception_during_index_is_classified_as_retry() -> None:
    orchestrator, _, inspector, store, indexer, lock = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        states=[pending_state(1, "source-v1")],
        inspector=ExplodingChunkInspector(),
    )
    result = orchestrator.process_document(1)
    assert result.outcome == "retry_scheduled"
    assert "inspect failed" in (result.error or "")
    assert indexer.calls == [1]
    state = store.get(1)
    assert state is not None and state.status is IndexStateStatus.RETRY
    assert state.attempts == 1
    assert lock.is_held(1) is False


def test_inspect_exception_during_verify_consumes_attempt_without_reindexing() -> None:
    orchestrator, _, _, store, indexer, lock = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        states=[IndexState(document_id=1, status=IndexStateStatus.INDEXED, indexed_fingerprint=None)],
        inspector=ExplodingChunkInspector(),
    )
    decision = ChangeDecision(document_id=1, change=ChangeKind.RECONCILE, action=IndexAction.VERIFY, reason="v")
    result = orchestrator.process_decision(decision)
    assert result.outcome == "retry_scheduled"
    assert indexer.calls == []
    state = store.get(1)
    assert state is not None and state.status is IndexStateStatus.RETRY
    assert state.attempts == 1
    assert lock.is_held(1) is False


def test_inspect_exception_during_verify_without_state_records_retry() -> None:
    # VERIFY est aussi produit pour un document avec chunks mais sans état ;
    # l'échec d'inspection doit enregistrer une tentative, pas lever NameError.
    orchestrator, _, _, store, indexer, lock = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        states=[],
        inspector=ExplodingChunkInspector(),
    )
    decision = ChangeDecision(
        document_id=1,
        change=ChangeKind.RECONCILE,
        action=IndexAction.VERIFY,
        reason="verify",
    )

    result = orchestrator.process_decision(decision)

    assert result.outcome == "retry_scheduled"
    assert "inspect failed" in (result.error or "")
    assert indexer.calls == []
    state = store.get(1)
    assert state is not None and state.status is IndexStateStatus.RETRY
    assert state.attempts == 1
    assert lock.is_held(1) is False


def test_inspect_exception_during_verify_without_state_at_max_is_failed() -> None:
    orchestrator, _, _, store, indexer, lock = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        states=[],
        inspector=ExplodingChunkInspector(),
        max_attempts=1,
    )
    decision = ChangeDecision(
        document_id=1,
        change=ChangeKind.RECONCILE,
        action=IndexAction.VERIFY,
        reason="verify",
    )

    result = orchestrator.process_decision(decision)

    assert result.outcome == "failed"
    assert indexer.calls == []
    state = store.get(1)
    assert state is not None and state.status is IndexStateStatus.FAILED
    assert state.attempts == 1
    assert state.next_retry_at is None
    assert lock.is_held(1) is False


def test_release_exception_does_not_mask_main_error() -> None:
    lock = FlakyLock(fail_release=True)
    store = FlakyStateStore([pending_state(1, "source-v1")], fail_save=True)
    orchestrator, _, _, _, _, _ = make_orchestrator(
        snapshots={1: snapshot(1)}, stats={1: good_stats(1)}, store=store, lock=lock
    )
    with pytest.raises(RuntimeError, match="store save failed") as excinfo:
        orchestrator.process_document(1)
    # l'erreur de release est attachee, pas masquee
    assert any("lock release failed" in n for n in getattr(excinfo.value, "__notes__", []))


# VERIFY conservative behavior

def test_verify_reconciles_consistent_index_without_reindexing() -> None:
    orchestrator, _, inspector, store, indexer, _ = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        stats={1: good_stats(1, fingerprint="index-v1")},
        states=[IndexState(document_id=1, status=IndexStateStatus.INDEXED, source_fingerprint=None, indexed_fingerprint=None, chunk_count=0)],
    )
    result = orchestrator.process_document(1)
    assert result.action is IndexAction.VERIFY
    assert result.outcome == "reconciled"
    assert indexer.calls == []
    assert inspector.calls
    state = store.get(1)
    assert state.status is IndexStateStatus.INDEXED
    assert state.indexed_fingerprint == "index-v1"


def test_verify_inconsistent_repeated_until_failed_without_reindexing() -> None:
    store = InMemoryIndexStateStore([IndexState(document_id=1, status=IndexStateStatus.INDEXED, source_fingerprint="source-v1", indexed_fingerprint=None)])
    source = FakeSnapshotSource({1: snapshot(1, "source-v1")})
    inspector = FakeChunkInspector({1: bad_stats(1)})
    indexer = FakeIndexer()
    lock = InMemoryDocumentLock()
    current = [NOW]

    def advancing_clock() -> datetime:
        return current[0]

    detector = DocumentChangeDetector(snapshots=source, chunks=inspector, states=store, max_attempts=2, clock=advancing_clock)
    orchestrator = DocumentIndexingOrchestrator(
        snapshots=source, chunks=inspector, states=store, indexer=indexer, lock=lock, detector=detector, clock=advancing_clock, max_attempts=2
    )
    decision = ChangeDecision(document_id=1, change=ChangeKind.RECONCILE, action=IndexAction.VERIFY, reason="v")

    first = orchestrator.process_decision(decision)
    # Une nouvelle vérification avant l'échéance respecte le backoff.
    early = orchestrator.process_decision(decision)
    current[0] = NOW + timedelta(seconds=30)
    second = orchestrator.process_decision(decision)

    assert first.outcome == "verify_inconsistent"
    assert early.outcome == "waiting"
    assert second.outcome == "failed"
    assert indexer.calls == []
    state = store.get(1)
    assert state is not None
    assert state.status is IndexStateStatus.FAILED
    assert state.attempts == 2
    assert state.next_retry_at is None


def test_stale_index_decision_at_max_attempts_is_blocked() -> None:
    # Une décision INDEX calculée avant qu'un autre worker n'épuise les
    # tentatives ne doit pas dépasser le plafond sous verrou.
    orchestrator, _, _, store, indexer, lock = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        states=[
            IndexState(
                document_id=1,
                status=IndexStateStatus.FAILED,
                attempts=3,
                last_error="timeout",
            )
        ],
        max_attempts=3,
    )
    decision = ChangeDecision(
        document_id=1,
        change=ChangeKind.RETRY,
        action=IndexAction.INDEX,
        reason="décision obsolète",
    )

    result = orchestrator.process_decision(decision)

    assert result.outcome == "blocked"
    assert indexer.calls == []
    state = store.get(1)
    assert state is not None
    assert state.status is IndexStateStatus.FAILED
    assert state.attempts == 3
    assert lock.is_held(1) is False


def test_stale_verify_decision_at_max_attempts_is_blocked() -> None:
    orchestrator, _, inspector, store, indexer, lock = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        stats={1: bad_stats(1)},
        states=[
            IndexState(
                document_id=1,
                status=IndexStateStatus.FAILED,
                attempts=3,
                last_error="timeout",
            )
        ],
        max_attempts=3,
    )
    decision = ChangeDecision(
        document_id=1,
        change=ChangeKind.RECONCILE,
        action=IndexAction.VERIFY,
        reason="décision obsolète",
    )

    result = orchestrator.process_decision(decision)

    assert result.outcome == "blocked"
    assert inspector.calls == []
    assert indexer.calls == []
    state = store.get(1)
    assert state is not None
    assert state.status is IndexStateStatus.FAILED
    assert state.attempts == 3
    assert lock.is_held(1) is False


def test_stale_index_decision_before_next_retry_waits() -> None:
    # Une décision INDEX ancienne ne doit pas court-circuiter le backoff
    # encore en cours.
    orchestrator, _, _, store, indexer, lock = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        states=[
            IndexState(
                document_id=1,
                status=IndexStateStatus.RETRY,
                attempts=1,
                source_fingerprint="source-v1",
                next_retry_at=NOW + timedelta(seconds=30),
            )
        ],
        max_attempts=3,
    )
    decision = ChangeDecision(
        document_id=1,
        change=ChangeKind.RETRY,
        action=IndexAction.INDEX,
        reason="décision obsolète",
    )

    result = orchestrator.process_decision(decision)

    assert result.outcome == "waiting"
    assert indexer.calls == []
    state = store.get(1)
    assert state is not None
    assert state.status is IndexStateStatus.RETRY
    assert state.attempts == 1
    assert state.next_retry_at == NOW + timedelta(seconds=30)
    assert lock.is_held(1) is False


def test_stale_verify_decision_before_next_retry_waits() -> None:
    orchestrator, _, inspector, store, indexer, lock = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        stats={1: bad_stats(1)},
        states=[
            IndexState(
                document_id=1,
                status=IndexStateStatus.RETRY,
                attempts=1,
                source_fingerprint="source-v1",
                next_retry_at=NOW + timedelta(seconds=30),
            )
        ],
        max_attempts=3,
    )
    decision = ChangeDecision(
        document_id=1,
        change=ChangeKind.RECONCILE,
        action=IndexAction.VERIFY,
        reason="décision obsolète",
    )

    result = orchestrator.process_decision(decision)

    assert result.outcome == "waiting"
    assert inspector.calls == []
    assert indexer.calls == []
    state = store.get(1)
    assert state is not None
    assert state.status is IndexStateStatus.RETRY
    assert state.attempts == 1
    assert state.next_retry_at == NOW + timedelta(seconds=30)
    assert lock.is_held(1) is False


def test_verify_does_not_reconcile_source_changed_after_detection() -> None:
    # Détection : source v1 + état v1 + index inconnu => VERIFY.
    # La source passe à v2 avant le verrou : les chunks inspectés ne
    # correspondent pas nécessairement à v2. On ne doit pas enregistrer
    # v2 comme indexé, sinon la modification serait perdue.
    source = SequenceFingerprintSource(["source-v1", "source-v2", "source-v2"])
    inspector = FakeChunkInspector({1: good_stats(1, fingerprint="index-v1")})
    store = InMemoryIndexStateStore(
        [
            IndexState(
                document_id=1,
                status=IndexStateStatus.INDEXED,
                source_fingerprint="source-v1",
                indexed_fingerprint=None,
                chunk_count=2,
            )
        ]
    )
    indexer = FakeIndexer()
    lock = InMemoryDocumentLock()
    detector = DocumentChangeDetector(
        snapshots=source,
        chunks=inspector,
        states=store,
        verify_indexed_chunks=True,
        clock=clock,
    )
    orchestrator = DocumentIndexingOrchestrator(
        snapshots=source,
        chunks=inspector,
        states=store,
        indexer=indexer,
        lock=lock,
        detector=detector,
        clock=clock,
        verify_indexed_chunks=True,
    )

    result = orchestrator.process_document(1)

    assert result.outcome == "stale_snapshot"
    assert indexer.calls == []
    state = store.get(1)
    assert state is not None
    assert state.status is IndexStateStatus.INDEXED
    assert state.source_fingerprint == "source-v1"
    assert lock.is_held(1) is False

    # La détection suivante voit la modification et propose INDEX.
    second = orchestrator.process_document(1)
    assert second.action is IndexAction.INDEX
    assert indexer.calls == [1]


# basic no-op / passthrough

def test_delete_state_removes_state() -> None:
    orchestrator, _, _, store, indexer, _ = make_orchestrator(snapshots={}, states=[IndexState(document_id=1, status=IndexStateStatus.INDEXED)])
    result = orchestrator.process_document(1)
    assert result.outcome == "deleted_state"
    assert indexer.calls == []
    assert store.get(1) is None


def test_delete_state_rechecks_snapshot_and_preserves_recreated_document_state() -> None:
    # Le document est absent à la détection, puis recréé avant l'exécution :
    # DELETE_STATE ne doit pas effacer l'état du document recréé.
    source = SequenceFingerprintSource([None, "source-v2"])
    inspector = FakeChunkInspector({1: good_stats(1, fingerprint="index-v2")})
    store = InMemoryIndexStateStore(
        [
            IndexState(
                document_id=1,
                status=IndexStateStatus.INDEXED,
                source_fingerprint="source-v2",
                indexed_fingerprint="index-v2",
                chunk_count=2,
            )
        ]
    )
    indexer = FakeIndexer()
    lock = InMemoryDocumentLock()
    detector = DocumentChangeDetector(snapshots=source, chunks=inspector, states=store, clock=clock)
    orchestrator = DocumentIndexingOrchestrator(
        snapshots=source,
        chunks=inspector,
        states=store,
        indexer=indexer,
        lock=lock,
        detector=detector,
        clock=clock,
    )

    result = orchestrator.process_document(1)

    assert result.outcome == "stale_snapshot"
    assert indexer.calls == []
    state = store.get(1)
    assert state is not None
    assert state.status is IndexStateStatus.INDEXED
    assert state.source_fingerprint == "source-v2"
    assert lock.is_held(1) is False


def test_process_event_uses_document_id() -> None:
    orchestrator, _, _, store, indexer, _ = make_orchestrator(
        snapshots={5: snapshot(5, "fp")}, stats={5: good_stats(5, fingerprint="idx")}
    )
    result = orchestrator.process_event(ChangeEvent(document_id=5, kind="created"))
    assert result.document_id == 5
    assert result.action is IndexAction.VERIFY
    assert result.outcome == "reconciled"
    assert indexer.calls == []
    assert store.get(5).status is IndexStateStatus.INDEXED


# IndexAction outcome coverage

def test_index_action_none_returns_skipped() -> None:
    """NONE -> skipped (aucune action à exécuter)."""
    orchestrator, _, _, store, indexer, lock = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        stats={1: good_stats(1, fingerprint="index-v1")},
        states=[pending_state(1, "source-v1")],
    )
    decision = ChangeDecision(
        document_id=1,
        change=ChangeKind.NONE,
        action=IndexAction.NONE,
        reason="aucun changement",
    )
    result = orchestrator.process_decision(decision)
    assert result.outcome == "skipped"
    assert result.action is IndexAction.NONE
    assert indexer.calls == []
    assert lock.is_held(1) is False


def test_index_action_wait_returns_waiting() -> None:
    """WAIT -> waiting (action différée, pas d'exécution maintenant)."""
    orchestrator, _, _, store, indexer, lock = make_orchestrator(
        snapshots={1: snapshot(1, "source-v1")},
        stats={1: good_stats(1, fingerprint="index-v1")},
        states=[pending_state(1, "source-v1")],
    )
    decision = ChangeDecision(
        document_id=1,
        change=ChangeKind.NEW,
        action=IndexAction.WAIT,
        reason="attente condition préalable",
    )
    result = orchestrator.process_decision(decision)
    assert result.outcome == "waiting"
    assert result.action is IndexAction.WAIT
    assert indexer.calls == []
    assert lock.is_held(1) is False


def test_index_action_blocked_returns_blocked() -> None:
    """BLOCKED -> blocked (action impossible, verrouillage)."""
    lock = InMemoryDocumentLock()
    assert lock.acquire(1) is True
    orchestrator, _, _, store, indexer, _ = make_orchestrator(
        snapshots={1: snapshot(1)},
        states=[pending_state(1, "source-v1")],
        indexer=FakeIndexer(),
        lock=lock,
    )
    decision = ChangeDecision(
        document_id=1,
        change=ChangeKind.NEW,
        action=IndexAction.BLOCKED,
        reason="verrouillage par processus concurrent",
    )
    result = orchestrator.process_decision(decision)
    assert result.outcome == "blocked"
    assert result.action is IndexAction.BLOCKED
    assert indexer.calls == []
    lock.release(1)

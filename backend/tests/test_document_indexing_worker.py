"""Tests pour le worker d'indexation SA-47 (DocumentIndexingWorker).

Ces tests valident le comportement du worker périodique sans dépendre de
PostgreSQL, Redis, Ollama ou Rim. Ils utilisent des fakes pour les adaptateurs.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.document_indexing import (
    ChangeDecision,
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
from app.main import DocumentIndexingWorker, _indexing_worker


# Reset global worker between tests
@pytest.fixture(autouse=True)
def reset_global_worker():
    global _indexing_worker
    _indexing_worker = None
    yield
    _indexing_worker = None


NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def clock() -> datetime:
    return NOW


class FakeSnapshotSource:
    def __init__(
        self,
        snapshots: dict[int, DocumentSnapshot] | None = None,
        *,
        list_ids: list[int] | None = None,
    ) -> None:
        self.snapshots = dict(snapshots or {})
        self._list_ids = list_ids or sorted(self.snapshots.keys())

    def get_snapshot(self, document_id: int) -> DocumentSnapshot | None:
        return self.snapshots.get(document_id)

    def list_document_ids(self, after_id: int = 0, limit: int = 100) -> list[int]:
        return [doc_id for doc_id in self._list_ids if doc_id > after_id][:limit]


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


def snapshot(document_id: int, fingerprint: str | None = "source-v1") -> DocumentSnapshot:
    return DocumentSnapshot(document_id=document_id, source_fingerprint=fingerprint)


def make_worker_with_fakes(
    *,
    snapshots: dict[int, DocumentSnapshot] | None = None,
    stats: dict[int, ChunkStats] | None = None,
    states: list[IndexState] | None = None,
    list_ids: list[int] | None = None,
    indexer: FakeIndexer | None = None,
    lock: InMemoryDocumentLock | None = None,
    max_attempts: int = 3,
    interval_seconds: float = 0.01,
    batch_size: int = 10,
    shutdown_timeout_seconds: float = 1.0,
) -> tuple[DocumentIndexingWorker, FakeSnapshotSource, FakeChunkInspector, InMemoryIndexStateStore, FakeIndexer, InMemoryDocumentLock]:
    """Crée un worker avec des fakes injectés (remplace _init_adapters)."""
    source = FakeSnapshotSource(snapshots, list_ids=list_ids)
    inspector = FakeChunkInspector(stats)
    store = InMemoryIndexStateStore(states)
    idx = indexer or FakeIndexer()
    lk = lock or InMemoryDocumentLock()

    detector = DocumentChangeDetector(
        snapshots=source,
        chunks=inspector,
        states=store,
        max_attempts=max_attempts,
        clock=clock,
        verify_indexed_chunks=True,
    )
    orchestrator = DocumentIndexingOrchestrator(
        snapshots=source,
        chunks=inspector,
        states=store,
        indexer=idx,
        lock=lk,
        detector=detector,
        max_attempts=max_attempts,
        clock=clock,
    )

    worker = DocumentIndexingWorker(
        interval_seconds=interval_seconds,
        batch_size=batch_size,
        shutdown_timeout_seconds=shutdown_timeout_seconds,
    )
    # Injecter les fakes et désactiver _init_adapters
    worker._snapshot_source = source
    worker._orchestrator = orchestrator
    worker._state_store = store
    worker._init_adapters = lambda: None  # type: ignore[method-assign]

    return worker, source, inspector, store, idx, lk


async def _wait_until(
    predicate,
    *,
    timeout: float = 10.0,
    interval: float = 0.01,
) -> bool:
    """Attend qu'une condition devienne vraie (synchronisation déterministe).

    Remplace les ``asyncio.sleep(<durée fixe>)`` qui rendaient les tests de
    pagination dépendants de la vitesse de la machine : un ``sleep`` trop court
    pouvait interrompre le worker avant la dernière page alors que la logique
    de production était correcte.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not predicate():
        if loop.time() >= deadline:
            return False
        await asyncio.sleep(interval)
    return True


@pytest.mark.asyncio
async def test_worker_start_stop() -> None:
    """Le worker démarre et s'arrête proprement."""
    worker, _, _, _, _, _ = make_worker_with_fakes(
        snapshots={1: snapshot(1)},
        states=[pending_state(1, "source-v1")],
    )

    await worker.start()
    assert worker._running is True
    assert worker._task is not None

    await worker.stop()
    assert worker._running is False
    assert worker._shutdown_event.is_set()


@pytest.mark.asyncio
async def test_worker_processes_documents() -> None:
    """Le worker traite les documents découverts."""
    worker, _, _, store, indexer, _ = make_worker_with_fakes(
        snapshots={1: snapshot(1), 2: snapshot(2)},
        stats={1: good_stats(1), 2: good_stats(2)},
        states=[pending_state(1, "source-v1"), pending_state(2, "source-v1")],
        interval_seconds=0.01,
    )

    await worker.start()
    # Laisser le temps à un cycle de s'exécuter
    await asyncio.sleep(0.05)
    await worker.stop()

    # Vérifier que les deux documents ont été indexés
    assert indexer.calls == [1, 2]
    assert store.get(1).status is IndexStateStatus.INDEXED
    assert store.get(2).status is IndexStateStatus.INDEXED


@pytest.mark.asyncio
async def test_worker_handles_error_per_document() -> None:
    """Une erreur sur un document n'arrête pas le traitement des autres."""
    indexer = FakeIndexer(fail_times=1, error=RuntimeError("ollama down"))

    worker, _, _, store, _, _ = make_worker_with_fakes(
        snapshots={1: snapshot(1), 2: snapshot(2)},
        stats={1: good_stats(1), 2: good_stats(2)},
        states=[pending_state(1, "source-v1"), pending_state(2, "source-v1")],
        indexer=indexer,
        interval_seconds=0.01,
    )

    await worker.start()
    await asyncio.sleep(0.05)
    await worker.stop()

    # Doc 1: échec -> retry_scheduled
    # Doc 2: succès -> indexed
    state1 = store.get(1)
    state2 = store.get(2)

    assert state1.status is IndexStateStatus.RETRY
    assert state1.attempts == 1
    assert state2.status is IndexStateStatus.INDEXED


@pytest.mark.asyncio
async def test_worker_respects_lock() -> None:
    """Le worker ne traite pas un document verrouillé."""
    lock = InMemoryDocumentLock()
    lock.acquire(1)  # Verrouiller le document 1

    worker, _, _, store, indexer, _ = make_worker_with_fakes(
        snapshots={1: snapshot(1), 2: snapshot(2)},
        stats={1: good_stats(1), 2: good_stats(2)},
        states=[pending_state(1, "source-v1"), pending_state(2, "source-v1")],
        lock=lock,
        interval_seconds=0.01,
    )

    await worker.start()
    await asyncio.sleep(0.05)
    await worker.stop()

    # Doc 1: locked (pas indexé)
    # Doc 2: indexed
    assert indexer.calls == [2]
    assert store.get(1).status is IndexStateStatus.PENDING
    assert store.get(2).status is IndexStateStatus.INDEXED


@pytest.mark.asyncio
async def test_worker_shutdown_waits_active_tasks() -> None:
    """L'arrêt attend les traitements en cours (avec timeout)."""
    # On utilise un indexer lent pour simuler un traitement long
    slow_indexer = FakeIndexer()
    original_index = slow_indexer.index_document

    def slow_index(doc_id: int) -> None:
        import time
        time.sleep(0.2)
        original_index(doc_id)

    slow_indexer.index_document = slow_index  # type: ignore

    worker, _, _, store, _, _ = make_worker_with_fakes(
        snapshots={1: snapshot(1), 2: snapshot(2)},
        stats={1: good_stats(1), 2: good_stats(2)},
        states=[pending_state(1, "source-v1"), pending_state(2, "source-v1")],
        indexer=slow_indexer,
        interval_seconds=0.01,
        shutdown_timeout_seconds=1.0,
    )

    await worker.start()
    # Lancer un cycle
    await asyncio.sleep(0.03)
    # Demander l'arrêt pendant que les tâches tournent
    await worker.stop()

    # Les deux documents doivent avoir été traités (timeout 1s > 0.2s * 2)
    assert store.get(1).status is IndexStateStatus.INDEXED
    assert store.get(2).status is IndexStateStatus.INDEXED


@pytest.mark.asyncio
async def test_worker_shutdown_timeout_logs_warning(caplog) -> None:
    """Un timeout d'arrêt logge un avertissement."""
    import time

    # Flag pour savoir quand le traitement a vraiment commencé
    processing_started = asyncio.Event()

    # Indexer très lent (synchrone), timeout court
    slow_indexer = FakeIndexer()

    def very_slow_index(doc_id: int) -> None:
        processing_started.set()  # Signal que le traitement a commencé
        time.sleep(2.0)
        slow_indexer.calls.append(doc_id)

    slow_indexer.index_document = very_slow_index  # type: ignore

    worker, _, _, _, _, _ = make_worker_with_fakes(
        snapshots={1: snapshot(1)},
        stats={1: good_stats(1)},
        states=[pending_state(1, "source-v1")],
        indexer=slow_indexer,
        interval_seconds=0.01,
        shutdown_timeout_seconds=0.1,  # Timeout très court
    )

    await worker.start()
    # Attendre que le traitement ait vraiment commencé
    await asyncio.wait_for(processing_started.wait(), timeout=1.0)
    with caplog.at_level("WARNING"):
        await worker.stop()

    assert "Timeout d'arrêt du worker" in caplog.text


@pytest.mark.asyncio
async def test_worker_no_duplicate_processing_per_batch() -> None:
    """Un document n'est pas traité deux fois dans le même batch."""
    worker, source, _, store, indexer, _ = make_worker_with_fakes(
        snapshots={1: snapshot(1)},
        stats={1: good_stats(1)},
        states=[pending_state(1, "source-v1")],
        interval_seconds=0.01,
    )

    await worker.start()
    await asyncio.sleep(0.05)
    await worker.stop()

    # Le worker fait un batch par cycle, un document par batch
    assert indexer.calls == [1]


@pytest.mark.asyncio
async def test_worker_batch_size_limit() -> None:
    """Le worker respecte la taille de batch configurée et pagine tous les documents."""
    snapshots = {i: snapshot(i) for i in range(1, 101)}
    stats = {i: good_stats(i) for i in range(1, 101)}
    states = [pending_state(i, "source-v1") for i in range(1, 101)]

    worker, _, _, _, indexer, _ = make_worker_with_fakes(
        snapshots=snapshots,
        stats=stats,
        states=states,
        batch_size=10,
        interval_seconds=0.01,
    )

    await worker.start()
    try:
        # Attente déterministe : on ne dépend pas d'un sleep fixe. Le worker
        # doit paginer 10 pages de 10 sans jamais bloquer au-delà du batch.
        completed = await _wait_until(lambda: len(indexer.calls) >= 100)
    finally:
        await worker.stop()

    assert completed, (
        f"Seulement {len(indexer.calls)} documents traités sur 100 "
        f"avec batch_size=10"
    )
    # Tous les 100 documents doivent être traités
    assert len(indexer.calls) == 100
    assert set(indexer.calls) == set(range(1, 101))


@pytest.mark.asyncio
async def test_worker_does_not_process_deleted_documents() -> None:
    """Le worker ne traite pas les documents supprimés (absents de list_document_ids)
    et nettoie automatiquement leurs états orphelins."""
    worker, source, inspector, store, indexer, _ = make_worker_with_fakes(
        snapshots={},  # Document supprimé -> ne sera pas dans list_document_ids
        stats={1: good_stats(1)},
        states=[IndexState(document_id=1, status=IndexStateStatus.INDEXED, source_fingerprint="source-v1")],
        interval_seconds=0.01,
    )

    await worker.start()
    await asyncio.sleep(0.05)
    await worker.stop()

    # Le document supprimé n'est pas redécouvert -> pas d'indexation
    assert indexer.calls == []
    # L'état orphelin est nettoyé automatiquement (nouvelle fonctionnalité de détection suppression physique)
    assert store.get(1) is None


@pytest.mark.asyncio
async def test_worker_does_not_reindex_unchanged() -> None:
    """Le worker ne réindexe pas un document déjà à jour."""
    worker, _, _, store, indexer, _ = make_worker_with_fakes(
        snapshots={1: snapshot(1, "source-v1")},
        stats={1: good_stats(1, fingerprint="index-v1")},
        states=[
            IndexState(
                document_id=1,
                status=IndexStateStatus.INDEXED,
                source_fingerprint="source-v1",
                indexed_fingerprint="index-v1",
                chunk_count=2,
            )
        ],
        interval_seconds=0.01,
    )

    await worker.start()
    await asyncio.sleep(0.05)
    await worker.stop()

    # Aucune indexation (détection UNCHANGED -> NONE)
    assert indexer.calls == []
    assert store.get(1).status is IndexStateStatus.INDEXED


@pytest.mark.asyncio
async def test_worker_pagination_all_pages() -> None:
    """Le worker parcourt toutes les pages de documents dans un cycle."""
    # Créer 120 documents, batch_size=50 -> 3 pages (50, 50, 20)
    snapshots = {i: snapshot(i) for i in range(1, 121)}
    stats = {i: good_stats(i) for i in range(1, 121)}
    states = [pending_state(i, "source-v1") for i in range(1, 121)]

    worker, _, _, store, indexer, _ = make_worker_with_fakes(
        snapshots=snapshots,
        stats=stats,
        states=states,
        batch_size=50,
        interval_seconds=0.01,
    )

    await worker.start()
    try:
        # Attente déterministe : même correctif que pour les autres tests de
        # pagination, un sleep fixe pouvait interrompre le cycle avant la 3e page.
        completed = await _wait_until(lambda: len(indexer.calls) >= 120)
    finally:
        await worker.stop()

    # Les 120 documents doivent avoir été traités au cours du cycle
    assert completed, (
        f"Cycle de pagination incomplet : {len(indexer.calls)} documents "
        f"traités sur 120"
    )
    assert len(indexer.calls) == 120, f"Expected 120 calls, got {len(indexer.calls)}: {indexer.calls}"
    # Vérifier que tous les IDs de 1 à 120 sont présents
    assert set(indexer.calls) == set(range(1, 121))


@pytest.mark.asyncio
async def test_worker_pagination_restarts_from_beginning() -> None:
    """Le cycle suivant recommence depuis le début (pas de curseur persistant)."""
    snapshots = {i: snapshot(i) for i in range(1, 121)}
    stats = {i: good_stats(i) for i in range(1, 121)}
    states = [pending_state(i, "source-v1") for i in range(1, 121)]

    worker, _, _, store, indexer, _ = make_worker_with_fakes(
        snapshots=snapshots,
        stats=stats,
        states=states,
        batch_size=50,
        interval_seconds=0.01,
    )

    await worker.start()

    # 1. Attendre que le premier cycle traite les 120 documents
    async def wait_for_count(count):
        while len(indexer.calls) < count:
            await asyncio.sleep(0.01)

    try:
        await asyncio.wait_for(wait_for_count(120), timeout=2.0)
    except asyncio.TimeoutError:
        pytest.fail(f"Premier cycle incomplet : {len(indexer.calls)} documents traités")
    
    # On capture les IDs du premier cycle et on nettoie
    first_cycle_ids = list(indexer.calls)
    indexer.calls.clear()

    # 2. On réinitialise les états pour que le prochain cycle les traite à nouveau
    # (Sinon le détecteur de changement les ignorerait car déjà INDEXED)
    for i in range(1, 121):
        state = store.get(i)
        if state:
            state.status = IndexStateStatus.PENDING
            store.save(state)

    # 3. Attendre que le second cycle traite à nouveau les 120 documents
    # (Prouve qu'il recommence à after_id=0 car sinon il ne verrait rien de nouveau)
    try:
        await asyncio.wait_for(wait_for_count(120), timeout=2.0)
    except asyncio.TimeoutError:
        pytest.fail(f"Second cycle incomplet : {len(indexer.calls)} documents traités")
    
    second_cycle_ids = list(indexer.calls)
    await worker.stop()

    assert set(range(1, 121)).issubset(set(first_cycle_ids))
    assert set(range(1, 121)).issubset(set(second_cycle_ids))


@pytest.mark.asyncio
async def test_worker_pagination_error_does_not_stop_next_pages() -> None:
    """Une erreur sur un document n'empêche pas les pages suivantes d'être traitées."""
    # 120 documents, batch_size=50 -> 3 pages (50, 50, 20)
    indexer = FakeIndexer(fail_times=2, error=RuntimeError("boom"))

    snapshots = {i: snapshot(i) for i in range(1, 121)}
    stats = {i: good_stats(i) for i in range(1, 121)}
    states = [pending_state(i, "source-v1") for i in range(1, 121)]

    worker, _, _, store, _, _ = make_worker_with_fakes(
        snapshots=snapshots,
        stats=stats,
        states=states,
        indexer=indexer,
        batch_size=50,
        interval_seconds=0.01,
    )

    await worker.start()
    try:
        # Attente déterministe de la 3e page : un sleep fixe interrompait
        # parfois le worker après 2 pages (100 documents) alors que la
        # logique de production continuait correctement.
        completed = await _wait_until(lambda: len(indexer.calls) >= 120)
    finally:
        await worker.stop()

    # Les 120 documents ont été tentés (appelés), même ceux après les erreurs
    assert completed, (
        f"Les pages suivantes n'ont pas été traitées après une erreur : "
        f"{len(indexer.calls)} documents tentés sur 120"
    )
    assert len(indexer.calls) == 120, f"Expected 120 calls, got {len(indexer.calls)}"
    assert set(indexer.calls) == set(range(1, 121))

    # FakeIndexer.fail_times=2 : les 2 premiers appels échouent. Les documents
    # sont traités dans l'ordre 1..120, donc les échecs portent sur doc 1 et 2.
    retry_count = sum(1 for i in range(1, 121) if store.get(i).status is IndexStateStatus.RETRY)
    assert retry_count >= 2, "Au moins 2 documents devraient être en retry"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
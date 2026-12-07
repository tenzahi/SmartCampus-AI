"""Tests unitaires pour les adaptateurs SA-47."""

from __future__ import annotations

from threading import Thread

from app.services.document_indexing import FunctionDocumentIndexer, InMemoryDocumentLock


def test_function_document_indexer_delegates() -> None:
    calls: list[int] = []

    def fn(document_id: int) -> None:
        calls.append(document_id)

    indexer = FunctionDocumentIndexer(fn)

    indexer.index_document(42)

    assert calls == [42]


def test_in_memory_document_lock_is_exclusive() -> None:
    lock = InMemoryDocumentLock()

    assert lock.acquire(1) is True
    assert lock.is_held(1) is True
    assert lock.acquire(1) is False

    lock.release(1)

    assert lock.is_held(1) is False
    assert lock.acquire(1) is True


def test_in_memory_document_lock_isolates_different_documents() -> None:
    lock = InMemoryDocumentLock()

    assert lock.acquire(1) is True
    assert lock.acquire(2) is True
    assert lock.is_held(1) is True
    assert lock.is_held(2) is True

    lock.release(1)

    assert lock.is_held(1) is False
    assert lock.is_held(2) is True

    lock.release(2)


def test_in_memory_document_lock_blocks_parallel_acquire() -> None:
    lock = InMemoryDocumentLock()
    results: list[bool] = []

    assert lock.acquire(7) is True

    def worker() -> None:
        results.append(lock.acquire(7))

    thread = Thread(target=worker)
    thread.start()
    thread.join()

    assert results == [False]
    lock.release(7)

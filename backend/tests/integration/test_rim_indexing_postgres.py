"""Tests d'integration reels SA-47 <-> Rim (PostgreSQL + Ollama bge-m3).

Ces tests ne contiennent ni faux service ni base memoire :

- les documents sont de vrais fichiers TXT ecrits sur disque ;
- l'extraction, le chunking, les embeddings et la persistance passent par
  les implementations reelles de la branche Rim ;
- PostgreSQL est la base reelle ``sa47_rim_test`` sur ``127.0.0.1:5435``,
  dont le schema est cree par les migrations Rim ;
- les embeddings sont produits par Ollama avec le modele ``bge-m3``.

Execution (depuis ``backend/`` avec la branche Rim fusionnee) :

    SA47_REAL_INTEGRATION=1 \\
    SA47_TEST_DATABASE_URL=postgresql+psycopg://... \\
    python -m pytest tests/integration/test_rim_indexing_postgres.py -q

Sans ``SA47_REAL_INTEGRATION=1`` ou sans les modules Rim, le fichier est
saute : il ne peut pas etre execute sur l'arbre SA-77 seul.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

pytest.importorskip(
    "app.db.models.document",
    reason="composants Rim SA-41 a SA-46 absents de l'arbre courant",
)

from sqlalchemy import create_engine, delete, insert, select, text, update
from sqlalchemy.orm import sessionmaker

from app.db.models import Document, DocumentChunk
from app.services.document_indexing.contracts import (
    EMBEDDING_DIMENSION,
    DocumentNotFoundError,
    IndexingFailedError,
)
from app.services.document_indexing.rim_integration import (
    PostgresAdvisoryDocumentLock,
    RimChunkInspector,
    RimDocumentIndexer,
    RimDocumentSnapshotSource,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("SA47_REAL_INTEGRATION") != "1",
    reason=(
        "definir SA47_REAL_INTEGRATION=1 pour executer les tests "
        "d'integration reels (PostgreSQL 5435 + Ollama bge-m3)"
    ),
)

TEST_DATABASE_URL = os.environ.get(
    "SA47_TEST_DATABASE_URL",
    (
        "postgresql+psycopg://smartcampus_test:smartcampus_test_pw"
        "@127.0.0.1:5435/sa47_rim_test"
    ),
)

PROGRAMME_ID = 1


@pytest.fixture(scope="module")
def engine():
    engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            for table in ("documents", "document_chunks", "programmes"):
                if (
                    connection.execute(
                        text("SELECT to_regclass(:name)"),
                        {"name": f"public.{table}"},
                    ).scalar()
                    is None
                ):
                    pytest.fail(
                        "Schema Rim absent : appliquer les migrations Rim sur "
                        f"{TEST_DATABASE_URL} avant ces tests."
                    )
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="module")
def session_factory(engine):
    return sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )


@pytest.fixture()
def created_documents(session_factory):
    document_ids: list[int] = []
    yield document_ids
    if document_ids:
        with session_factory() as db:
            db.execute(
                delete(Document).where(Document.id.in_(document_ids))
            )
            db.commit()


def _write_txt(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def _create_document(
    session_factory,
    created_documents: list[int],
    file_path: Path,
    *,
    original_filename: str = "cours.txt",
    content_hash: str | None = "source-v1",
    current_version: int = 1,
) -> int:
    with session_factory() as db:
        table = Document.__table__
        document_id = db.execute(
            insert(table)
            .values(
                filename=file_path.name,
                original_filename=original_filename,
                file_path=str(file_path),
                content_type="text/plain",
                file_size=file_path.stat().st_size,
                programme_id=PROGRAMME_ID,
                status="uploaded",
                content_hash=content_hash,
                current_version=current_version,
            )
            .returning(table.c.id)
        ).scalar_one()
        db.commit()
        created_documents.append(document_id)
        return document_id


def _reload(session_factory, document_id: int) -> Document:
    with session_factory() as db:
        document = db.get(Document, document_id)
        assert document is not None
        return document


def _chunks(
    session_factory,
    document_id: int,
    version: int | None = None,
) -> list[DocumentChunk]:
    with session_factory() as db:
        statement = select(DocumentChunk).where(
            DocumentChunk.document_id == document_id
        )
        if version is not None:
            statement = statement.where(
                DocumentChunk.document_version == version
            )
        statement = statement.order_by(
            DocumentChunk.document_version,
            DocumentChunk.chunk_index,
        )
        return list(db.scalars(statement).all())


def _dimensions(session_factory, document_id: int, version: int) -> list[int]:
    with session_factory() as db:
        rows = db.execute(
            text(
                """
                SELECT vector_dims(embedding)
                FROM document_chunks
                WHERE document_id = :document_id
                  AND document_version = :version
                ORDER BY chunk_index
                """
            ),
            {"document_id": document_id, "version": version},
        ).scalars().all()
    return [int(value) for value in rows]


def test_index_document_persists_real_chunks_and_exposes_version(
    session_factory,
    created_documents,
    tmp_path,
):
    content = (
        "SmartCampus AI indexe reellement ce document pedagogique. "
        "Le cycle ingenieur comporte plusieurs specialites. "
    ) * 40
    file_path = _write_txt(tmp_path, "cours.txt", content)
    document_id = _create_document(
        session_factory,
        created_documents,
        file_path,
    )

    indexer = RimDocumentIndexer(session_factory)
    indexer.index_document(document_id)

    document = _reload(session_factory, document_id)
    assert document.indexed_version == 1
    assert document.current_version == 1
    assert document.indexing_error is None

    chunks = _chunks(session_factory, document_id, version=1)
    assert len(chunks) > 1
    assert [chunk.chunk_index for chunk in chunks] == list(
        range(len(chunks))
    )
    assert all(
        chunk.document_version == document.indexed_version
        for chunk in chunks
    )
    assert all(chunk.etablissement == "IIT" for chunk in chunks)
    assert all(chunk.programme for chunk in chunks)
    assert all(chunk.titre_document == "cours.txt" for chunk in chunks)
    assert all(chunk.contenu.strip() for chunk in chunks)
    assert all(
        chunk.content_hash
        == hashlib.sha256(chunk.contenu.encode("utf-8")).hexdigest()
        for chunk in chunks
    )
    assert _dimensions(session_factory, document_id, 1) == [
        EMBEDDING_DIMENSION
    ] * len(chunks)

    stats = RimChunkInspector(session_factory).inspect(document_id)
    assert stats.is_consistent()
    assert stats.chunk_count == len(chunks)
    assert stats.distinct_chunk_indexes == len(chunks)
    assert stats.has_complete_content_hashes()
    assert stats.indexed_fingerprint is not None

    with session_factory() as db:
        violations = db.execute(
            text(
                """
                SELECT count(*)
                FROM document_chunks AS c
                JOIN documents AS d ON d.id = c.document_id
                WHERE c.document_id = :document_id
                  AND c.document_version <> d.indexed_version
                """
            ),
            {"document_id": document_id},
        ).scalar_one()
    assert violations == 0

    snapshots = RimDocumentSnapshotSource(session_factory)
    snapshot = snapshots.get_snapshot(document_id)
    assert snapshot is not None
    assert snapshot.source_fingerprint == "source-v1"
    assert document_id in snapshots.list_document_ids(
        after_id=document_id - 1,
        limit=10,
    )


def test_failure_keeps_previous_version_and_records_error(
    session_factory,
    created_documents,
    tmp_path,
):
    file_path = _write_txt(
        tmp_path,
        "v1.txt",
        "Contenu de la version un. " * 30,
    )
    document_id = _create_document(
        session_factory,
        created_documents,
        file_path,
    )
    indexer = RimDocumentIndexer(session_factory)
    indexer.index_document(document_id)

    before = _reload(session_factory, document_id)
    assert before.indexed_version == 1
    before_chunks = _chunks(session_factory, document_id, version=1)
    assert before_chunks
    before_fingerprint = RimChunkInspector(
        session_factory
    ).inspect(document_id).indexed_fingerprint

    missing_file = tmp_path / "absent.txt"
    with session_factory() as db:
        table = Document.__table__
        db.execute(
            update(table)
            .where(table.c.id == document_id)
            .values(current_version=2, file_path=str(missing_file))
        )
        db.commit()

    with pytest.raises(IndexingFailedError) as excinfo:
        indexer.index_document(document_id)
    assert "DocumentExtractionError" in str(excinfo.value)

    after = _reload(session_factory, document_id)
    assert after.current_version == 2
    assert after.indexed_version == 1
    assert after.indexing_error
    assert "DocumentExtractionError" in after.indexing_error

    after_chunks = _chunks(session_factory, document_id, version=1)
    assert len(after_chunks) == len(before_chunks)
    assert _chunks(session_factory, document_id, version=2) == []

    stats = RimChunkInspector(session_factory).inspect(document_id)
    assert stats.is_consistent()
    assert stats.indexed_fingerprint == before_fingerprint


def test_reindex_new_version_switches_exposed_chunks(
    session_factory,
    created_documents,
    tmp_path,
):
    first_file = _write_txt(
        tmp_path,
        "v1.txt",
        "Version un du support pedagogique. " * 30,
    )
    document_id = _create_document(
        session_factory,
        created_documents,
        first_file,
    )
    indexer = RimDocumentIndexer(session_factory)
    indexer.index_document(document_id)
    first_chunks = _chunks(session_factory, document_id, version=1)
    assert first_chunks

    second_file = _write_txt(
        tmp_path,
        "v2.txt",
        "Version deux, contenu entierement different. " * 40,
    )
    with session_factory() as db:
        table = Document.__table__
        db.execute(
            update(table)
            .where(table.c.id == document_id)
            .values(
                file_path=str(second_file),
                current_version=2,
                content_hash="source-v2",
            )
        )
        db.commit()

    indexer.index_document(document_id)

    document = _reload(session_factory, document_id)
    assert document.indexed_version == 2
    assert document.indexing_error is None

    second_chunks = _chunks(session_factory, document_id, version=2)
    assert second_chunks
    assert all(chunk.document_version == 2 for chunk in second_chunks)
    assert all("deux" in chunk.contenu.lower() for chunk in second_chunks)

    stats = RimChunkInspector(session_factory).inspect(document_id)
    assert stats.is_consistent()
    assert stats.chunk_count == len(second_chunks)
    assert stats.indexed_fingerprint is not None

    # Les chunks historiques sont conserves mais ne sont pas exposes : seule
    # la version pointee par documents.indexed_version est inspectee.
    assert len(_chunks(session_factory, document_id, version=1)) == len(
        first_chunks
    )


def test_advisory_lock_serializes_indexers(engine):
    document_id = 2_000_000_000
    first = PostgresAdvisoryDocumentLock(engine)
    second = PostgresAdvisoryDocumentLock(engine)

    try:
        assert first.acquire(document_id) is True
        assert first.acquire(document_id) is False
        assert second.acquire(document_id) is False

        first.release(document_id)
        assert second.acquire(document_id) is True
        second.release(document_id)
    finally:
        first.release(document_id)
        second.release(document_id)


def test_absent_document_is_reported(session_factory):
    absent_id = 2_147_000_000

    assert RimDocumentSnapshotSource(
        session_factory
    ).get_snapshot(absent_id) is None

    with pytest.raises(DocumentNotFoundError):
        RimDocumentIndexer(session_factory).index_document(absent_id)

    stats = RimChunkInspector(session_factory).inspect(absent_id)
    assert stats.chunk_count == 0
    assert stats.indexed_fingerprint is None
    assert not stats.is_consistent()

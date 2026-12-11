"""Adaptateurs reels SA-47 branches sur les services Rim (SA-41 -> SA-46).

Ce module relie les Protocols de :mod:`contracts` aux composants reels de la
branche Rim :

- ``app.db.models.Document`` / ``DocumentChunk`` ;
- ``app.services.document_extraction.extract_document`` ;
- ``app.services.document_chunking.chunk_pages`` ;
- ``app.services.embedding_service.generate_embeddings`` (bge-m3, 1024 dim) ;
- ``app.services.document_chunk_service.DocumentChunkService``.

Il ne contient aucun faux service et ne modifie ni le schema ni la logique
Rim. Les imports Rim sont paresseux : le package SA-47 reste importable tant
que la branche Rim n'est pas fusionnee ; l'utilisation des adaptateurs leve
alors ``IntegrationNotConfiguredError``.

Invariant de persistance applique par :class:`RimDocumentIndexer` :

- extraction, decoupage et embeddings sont calcules hors transaction ;
- l'ecriture des chunks, la verification de leur nombre et la mise a jour de
  ``documents.indexed_version`` ont lieu dans une seule transaction ;
- en cas d'echec, la transaction est annulee : l'ancienne version exposee et
  ses chunks restent intacts, aucun chunk partiel n'est visible, et l'erreur
  est consignee dans ``documents.indexing_error`` ;
- apres commit, ``document_chunks.document_version`` de la version exposee
  est egal a ``documents.indexed_version`` (contrat SA-51).

Les versions historiques de chunks sont conservees : SA-47 n'en supprime
aucune. Seule la version cible est remplacee lors d'une reindexation, ce qui
rend l'operation idempotente.

Defaut Rim constate (non corrige ici) : ``Document`` declare une cle
etrangere vers ``programmes_pedagogiques``, mais aucun modele SQLAlchemy ne
declare cette table dans ``Base.metadata``. Un flush ORM d'un ``Document``
leve donc ``NoReferencedTableError``. Pour ne pas modifier Rim sans
validation, les lectures/ecritures de ``documents`` passent par
``Document.__table__`` en Core SQL ; ``DocumentChunkService`` reste utilise
tel quel pour les chunks. Correction recommandee cote Rim : ajouter le
modele ``ProgrammePedagogique`` (ou retirer cette FK du modele si la
relation n'est pas geree par l'ORM).
"""

from __future__ import annotations

import hashlib
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from types import SimpleNamespace
from typing import Any

from sqlalchemy import func, select, text, update
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session

from .contracts import (
    EMBEDDING_DIMENSION,
    ChunkConsistencyError,
    ChunkInspector,
    ChunkStats,
    DocumentIndexer,
    DocumentLock,
    DocumentNotFoundError,
    DocumentSnapshot,
    DocumentSnapshotSource,
    IndexingFailedError,
    IntegrationNotConfiguredError,
    normalize_fingerprint,
)

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], Session]

# Namespace des verrous consultatifs PostgreSQL propres a SA-47.
DEFAULT_LOCK_NAMESPACE = 47

_INT4_MIN = -(2**31)
_INT4_MAX = 2**31 - 1

_RIM_MISSING_MESSAGE = (
    "Les composants Rim SA-41 a SA-46 sont absents de l'arbre courant. "
    "Fusionner la branche document-rag-rim avant d'utiliser les "
    "adaptateurs reels SA-47."
)


@lru_cache(maxsize=1)
def _load_rim() -> SimpleNamespace:
    """Charge les composants Rim reels, une seule fois.

    L'import est paresseux pour que le package SA-47 reste importable sans
    la branche Rim. Une exception d'import n'est pas mise en cache par
    ``lru_cache`` : elle sera donc reessayee a l'appel suivant.
    """

    try:
        from app.db.models import Document, DocumentChunk
        from app.services.document_chunk_service import DocumentChunkService
        from app.services.document_chunking import chunk_pages
        from app.services.document_extraction import extract_document
        from app.services.embedding_service import (
            EMBEDDING_DIMENSION as RIM_EMBEDDING_DIMENSION,
            generate_embeddings,
        )
    except ImportError as exc:  # pragma: no cover - depend de Rim
        raise IntegrationNotConfiguredError(_RIM_MISSING_MESSAGE) from exc

    if RIM_EMBEDDING_DIMENSION != EMBEDDING_DIMENSION:  # pragma: no cover
        raise IntegrationNotConfiguredError(
            "Dimension d'embedding Rim incompatible avec le contrat SA-47 : "
            f"{RIM_EMBEDDING_DIMENSION} != {EMBEDDING_DIMENSION}."
        )

    return SimpleNamespace(
        Document=Document,
        DocumentChunk=DocumentChunk,
        DocumentChunkService=DocumentChunkService,
        chunk_pages=chunk_pages,
        extract_document=extract_document,
        generate_embeddings=generate_embeddings,
    )


# ----------------------------------------------------------------------
# Lecture de l'etat expose
# ----------------------------------------------------------------------
_CHUNK_STATS_SQL = text(
    """
    SELECT
        c.chunk_index AS chunk_index,
        c.content_hash AS content_hash,
        COALESCE(
            c.content_hash,
            'md5:' || md5(c.contenu)
        ) AS chunk_fingerprint,
        vector_dims(c.embedding) AS embedding_dimension,
        CASE WHEN c.embedding IS NULL THEN 1 ELSE 0 END AS null_embedding
    FROM document_chunks AS c
    JOIN documents AS d ON d.id = c.document_id
    WHERE c.document_id = :document_id
      AND d.indexed_version IS NOT NULL
      AND c.document_version = d.indexed_version
    ORDER BY c.chunk_index, c.id
    """
)

_SOURCE_SQL = text(
    """
    SELECT
        d.id AS document_id,
        d.file_path AS file_path,
        d.current_version AS current_version,
        d.original_filename AS original_filename,
        p.etablissement AS etablissement,
        p.nom AS programme
    FROM documents AS d
    JOIN programmes AS p ON p.id = d.programme_id
    WHERE d.id = :document_id
    """
)


def compute_index_fingerprint(rows: list[Any]) -> str | None:
    """Calcule une empreinte stable des chunks exposes.

    L'empreinte couvre l'ordre, l'index, le hash de contenu (ou un repli
    ``md5`` calcule en SQL) et la dimension d'embedding. Elle ne depend
    d'aucun etat interne de SA-47 et peut donc etre recalculee a l'identique
    par :class:`RimChunkInspector` et par le detecteur SA-48.
    """

    if not rows:
        return None

    digest = hashlib.sha256()
    for row in rows:
        digest.update(str(int(row.chunk_index)).encode("ascii"))
        digest.update(b"\x1f")
        digest.update(str(row.chunk_fingerprint or "").encode("utf-8"))
        digest.update(b"\x1f")
        dimension = row.embedding_dimension
        digest.update(
            ("" if dimension is None else str(int(dimension))).encode("ascii")
        )
        digest.update(b"\x1e")
    return digest.hexdigest()


class RimDocumentSnapshotSource(DocumentSnapshotSource):
    """Lecture de ``documents`` fournie par SA-42.

    ``source_fingerprint`` provient de ``documents.content_hash``. SA-47 ne
    l'interprete pas et ne l'ecrit jamais : la semantique de cette colonne
    reste la propriete de SA-42/SA-44 a SA-46.
    """

    def __init__(self, session_factory: SessionFactory) -> None:
        if not callable(session_factory):
            raise TypeError("session_factory doit etre appelable.")
        self._session_factory = session_factory

    def get_snapshot(self, document_id: int) -> DocumentSnapshot | None:
        if document_id <= 0:
            raise ValueError("document_id doit etre strictement positif.")

        rim = _load_rim()
        table = rim.Document.__table__
        with self._session_factory() as db:
            row = db.execute(
                select(table.c.id, table.c.content_hash).where(
                    table.c.id == document_id
                )
            ).first()
            if row is None:
                return None
            return DocumentSnapshot(
                document_id=row.id,
                source_fingerprint=normalize_fingerprint(row.content_hash),
            )

    def list_document_ids(
        self,
        after_id: int = 0,
        limit: int = 100,
    ) -> list[int]:
        if limit < 1:
            raise ValueError("limit doit etre superieur ou egal a 1.")

        rim = _load_rim()
        with self._session_factory() as db:
            statement = (
                select(rim.Document.id)
                .where(rim.Document.id > after_id)
                .order_by(rim.Document.id)
                .limit(limit)
            )
            return list(db.scalars(statement).all())


class RimChunkInspector(ChunkInspector):
    """Inspection des chunks exposes (``document_version = indexed_version``).

    Les versions historiques ne sont volontairement pas comptees : SA-51 ne
    lit que la version pointee par ``documents.indexed_version``.
    """

    def __init__(self, session_factory: SessionFactory) -> None:
        if not callable(session_factory):
            raise TypeError("session_factory doit etre appelable.")
        self._session_factory = session_factory

    def inspect(self, document_id: int) -> ChunkStats:
        if document_id <= 0:
            raise ValueError("document_id doit etre strictement positif.")

        _load_rim()
        with self._session_factory() as db:
            rows = db.execute(
                _CHUNK_STATS_SQL,
                {"document_id": document_id},
            ).all()

        indexes = [int(row.chunk_index) for row in rows]
        dimensions = [
            int(row.embedding_dimension)
            for row in rows
            if row.embedding_dimension is not None
        ]
        return ChunkStats(
            document_id=document_id,
            chunk_count=len(rows),
            distinct_chunk_indexes=len(set(indexes)),
            null_content_hash_count=sum(
                1 for row in rows if row.content_hash is None
            ),
            null_embedding_count=sum(
                int(row.null_embedding or 0) for row in rows
            ),
            min_embedding_dimension=min(dimensions) if dimensions else None,
            max_embedding_dimension=max(dimensions) if dimensions else None,
            indexed_fingerprint=compute_index_fingerprint(list(rows)),
            first_chunk_index=min(indexes) if indexes else None,
            last_chunk_index=max(indexes) if indexes else None,
        )


# ----------------------------------------------------------------------
# Verrou consultatif PostgreSQL
# ----------------------------------------------------------------------
class PostgresAdvisoryDocumentLock(DocumentLock):
    """Verrou par document base sur ``pg_try_advisory_lock``.

    Le verrou de session est porte par une connexion dediee conservee
    jusqu'a ``release``. L'objet est non reentrant : un second ``acquire``
    sur le meme identifiant renvoie ``False`` meme dans le meme processus.
    """

    def __init__(
        self,
        engine: Engine,
        namespace: int = DEFAULT_LOCK_NAMESPACE,
    ) -> None:
        if not _INT4_MIN <= namespace <= _INT4_MAX:
            raise ValueError("namespace doit tenir dans un entier 32 bits.")
        self._engine = engine
        self._namespace = namespace
        self._guard = threading.Lock()
        self._held: dict[int, Connection] = {}

    def acquire(self, document_id: int) -> bool:
        self._validate_document_id(document_id)

        with self._guard:
            if document_id in self._held:
                return False

            connection = self._engine.connect()
            try:
                acquired = connection.execute(
                    text(
                        "SELECT pg_try_advisory_lock("
                        ":namespace, :document_id)"
                    ),
                    {
                        "namespace": self._namespace,
                        "document_id": document_id,
                    },
                ).scalar()
            except Exception:
                connection.close()
                raise

            if not acquired:
                connection.close()
                return False

            self._held[document_id] = connection
            return True

    def release(self, document_id: int) -> None:
        self._validate_document_id(document_id)

        with self._guard:
            connection = self._held.pop(document_id, None)
        if connection is None:
            return

        try:
            connection.execute(
                text(
                    "SELECT pg_advisory_unlock("
                    ":namespace, :document_id)"
                ),
                {
                    "namespace": self._namespace,
                    "document_id": document_id,
                },
            )
        finally:
            connection.close()

    @staticmethod
    def _validate_document_id(document_id: int) -> None:
        if not _INT4_MIN <= document_id <= _INT4_MAX:
            raise ValueError(
                "document_id doit tenir dans un entier PostgreSQL 32 bits."
            )


# ----------------------------------------------------------------------
# Indexation atomique
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class _SourceSpec:
    document_id: int
    file_path: str
    version: int
    title: str
    etablissement: str
    programme: str | None


class RimDocumentIndexer(DocumentIndexer):
    """Compose les services Rim reels en une indexation atomique.

    ``session_factory`` doit produire des sessions liees a la base qui porte
    le schema Rim. Les fonctions d'extraction, de decoupage et d'embedding
    sont injectables pour les diagnostics, mais leurs valeurs par defaut sont
    les implementations reelles de Rim.
    """

    def __init__(
        self,
        session_factory: SessionFactory,
        *,
        extract_document: Callable[[str], Any] | None = None,
        chunk_pages: Callable[[list[dict]], Any] | None = None,
        generate_embeddings: Callable[[list[str]], Any] | None = None,
        success_status: str | None = None,
        failure_status: str | None = None,
    ) -> None:
        if not callable(session_factory):
            raise TypeError("session_factory doit etre appelable.")
        self._session_factory = session_factory
        self._extract_document = extract_document
        self._chunk_pages = chunk_pages
        self._generate_embeddings = generate_embeddings
        self._success_status = success_status
        self._failure_status = failure_status

    def index_document(self, document_id: int) -> None:
        """Indexe le document et met a jour ``indexed_version`` atomiquement.

        Levee d'erreur : ``IntegrationNotConfiguredError`` si Rim est absent,
        ``DocumentNotFoundError`` si le document n'existe plus, et
        ``IndexingFailedError`` / ``ChunkConsistencyError`` pour tout echec
        reel (extraction, chunking, embeddings ou persistance).
        """

        if document_id <= 0:
            raise ValueError("document_id doit etre strictement positif.")

        rim = _load_rim()
        source = self._read_source(document_id)
        if source is None:
            raise DocumentNotFoundError(
                f"Document {document_id} introuvable."
            )

        try:
            chunks, embeddings = self._build_index(source, rim)
        except DocumentNotFoundError:
            raise
        except Exception as exc:
            self._record_failure(source, exc)
            if isinstance(exc, (IndexingFailedError, ChunkConsistencyError)):
                raise
            raise IndexingFailedError(
                f"Echec de preparation de l'index du document "
                f"{document_id} : {type(exc).__name__}: {exc}"
            ) from exc

        try:
            self._persist(source, chunks, embeddings, rim)
        except DocumentNotFoundError:
            raise
        except Exception as exc:
            self._record_failure(source, exc)
            if isinstance(exc, (IndexingFailedError, ChunkConsistencyError)):
                raise
            raise IndexingFailedError(
                f"Echec de persistance de l'index du document "
                f"{document_id} : {type(exc).__name__}: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # Etapes
    # ------------------------------------------------------------------
    def _read_source(self, document_id: int) -> _SourceSpec | None:
        with self._session_factory() as db:
            row = db.execute(
                _SOURCE_SQL,
                {"document_id": document_id},
            ).mappings().first()

        if row is None:
            return None

        version = row["current_version"]
        if not isinstance(version, int) or version <= 0:
            raise ChunkConsistencyError(
                f"current_version invalide pour le document {document_id} : "
                f"{version!r}."
            )

        etablissement = row["etablissement"]
        if not isinstance(etablissement, str) or not (
            etablissement.strip()
        ):
            raise ChunkConsistencyError(
                f"etablissement absent pour le document {document_id}."
            )

        return _SourceSpec(
            document_id=document_id,
            file_path=row["file_path"],
            version=version,
            title=row["original_filename"],
            etablissement=etablissement.strip(),
            programme=row["programme"],
        )

    def _build_index(
        self,
        source: _SourceSpec,
        rim: SimpleNamespace,
    ) -> tuple[list[dict], list[list[float]]]:
        extract_document = (
            self._extract_document or rim.extract_document
        )
        chunk_pages = self._chunk_pages or rim.chunk_pages
        generate_embeddings = (
            self._generate_embeddings or rim.generate_embeddings
        )

        pages = extract_document(source.file_path)
        if not isinstance(pages, list):
            raise ChunkConsistencyError(
                "extract_document doit retourner une liste de pages."
            )

        chunks = chunk_pages(pages)
        if not chunks:
            raise ChunkConsistencyError(
                f"Aucun chunk produit pour le document {source.document_id}."
            )

        texts: list[str] = []
        seen_indexes: set[int] = set()
        for chunk in chunks:
            chunk_index = chunk.get("chunk_index")
            if not isinstance(chunk_index, int) or chunk_index < 0:
                raise ChunkConsistencyError(
                    "chunk_index invalide dans la sortie de chunk_pages."
                )
            if chunk_index in seen_indexes:
                raise ChunkConsistencyError(
                    f"chunk_index duplique : {chunk_index}."
                )
            seen_indexes.add(chunk_index)

            content = chunk.get("contenu")
            if not isinstance(content, str) or not content.strip():
                raise ChunkConsistencyError(
                    f"Contenu vide pour le chunk {chunk_index}."
                )
            texts.append(content)

        embeddings = generate_embeddings(texts)
        if len(embeddings) != len(chunks):
            raise ChunkConsistencyError(
                "Nombre d'embeddings different du nombre de chunks : "
                f"{len(embeddings)} != {len(chunks)}."
            )
        for embedding in embeddings:
            if len(embedding) != EMBEDDING_DIMENSION:
                raise ChunkConsistencyError(
                    "Dimension d'embedding incorrecte : "
                    f"{len(embedding)} au lieu de {EMBEDDING_DIMENSION}."
                )

        return list(chunks), list(embeddings)

    def _persist(
        self,
        source: _SourceSpec,
        chunks: list[dict],
        embeddings: list[list[float]],
        rim: SimpleNamespace,
    ) -> None:
        rows = [
            {
                "document_id": source.document_id,
                "document_version": source.version,
                "etablissement": source.etablissement,
                "programme": source.programme,
                "titre_document": source.title,
                "page": chunk.get("page"),
                "chunk_index": chunk["chunk_index"],
                "contenu": chunk["contenu"],
                "embedding": embedding,
                "content_hash": hashlib.sha256(
                    chunk["contenu"].encode("utf-8")
                ).hexdigest(),
            }
            for chunk, embedding in zip(chunks, embeddings)
        ]

        document_table = rim.Document.__table__
        with self._session_factory() as db:
            try:
                document = db.execute(
                    select(
                        document_table.c.id,
                        document_table.c.current_version,
                    )
                    .where(document_table.c.id == source.document_id)
                    .with_for_update()
                ).first()

                if document is None:
                    raise DocumentNotFoundError(
                        f"Document {source.document_id} introuvable."
                    )

                if document.current_version != source.version:
                    raise IndexingFailedError(
                        "La version du document a change pendant "
                        f"l'indexation ({source.version} -> "
                        f"{document.current_version}) : indexation annulee."
                    )

                # Reindexation idempotente de la version cible uniquement.
                rim.DocumentChunkService.delete_document_chunks(
                    db,
                    source.document_id,
                    source.version,
                )
                rim.DocumentChunkService.create_chunks(db, rows)

                stored = db.execute(
                    select(func.count())
                    .select_from(rim.DocumentChunk)
                    .where(
                        rim.DocumentChunk.document_id
                        == source.document_id,
                        rim.DocumentChunk.document_version
                        == source.version,
                    )
                ).scalar_one()
                if stored != len(rows):
                    raise ChunkConsistencyError(
                        "Chunks persistes incomplets : "
                        f"{stored} enregistres sur {len(rows)} attendus."
                    )

                # Meme transaction : la version exposee bascule vers des
                # chunks deja ecrits et verifies.
                values: dict[str, Any] = {
                    "indexed_version": source.version,
                    "indexing_error": None,
                }
                if self._success_status is not None:
                    values["status"] = self._success_status
                db.execute(
                    update(document_table)
                    .where(document_table.c.id == source.document_id)
                    .values(**values)
                )

                db.commit()
            except Exception:
                db.rollback()
                raise

    def _record_failure(
        self,
        source: _SourceSpec,
        error: Exception,
    ) -> None:
        message = self._format_error(error)
        try:
            rim = _load_rim()
            table = rim.Document.__table__
            values: dict[str, Any] = {"indexing_error": message}
            if self._failure_status is not None:
                values["status"] = self._failure_status
            with self._session_factory() as db:
                # La clause de version empeche d'inscrire une erreur sur une
                # version plus recente que celle effectivement tentee.
                db.execute(
                    update(table)
                    .where(
                        table.c.id == source.document_id,
                        table.c.current_version == source.version,
                    )
                    .values(**values)
                )
                db.commit()
        except Exception:  # pragma: no cover - defense en profondeur
            logger.exception(
                "Impossible d'enregistrer indexing_error pour "
                "document_id=%s",
                source.document_id,
            )

    @staticmethod
    def _format_error(error: Exception) -> str:
        message = str(error).strip()
        formatted = (
            f"{type(error).__name__}: {message}"
            if message
            else type(error).__name__
        )
        return formatted[:8000]


__all__ = [
    "DEFAULT_LOCK_NAMESPACE",
    "PostgresAdvisoryDocumentLock",
    "RimChunkInspector",
    "RimDocumentIndexer",
    "RimDocumentSnapshotSource",
    "compute_index_fingerprint",
]

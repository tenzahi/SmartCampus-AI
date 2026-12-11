"""SA-47 - detection des changements et interfaces d'indexation documentaire.

Le coeur du package reste volontairement independant du schema SQL non encore
fourni par SA-42 a SA-46 :

- aucun modele SQLAlchemy pour ``documents`` / ``document_chunks`` ;
- aucune migration ;
- aucune reimplementation de ``index_document`` ;
- aucun appel reel a PostgreSQL, Redis ou Ollama.

Les seuls points de branchement sont les ``Protocols`` de
:mod:`app.services.document_indexing.contracts`.

Le module optionnel :mod:`app.services.document_indexing.rim_integration`
fournit les adaptateurs reels (PostgreSQL, extraction, chunking, bge-m3)
lorsque la branche Rim est presente. Il n'est pas importe ici afin que le
coeur SA-47 reste utilisable sans Rim.
"""

from __future__ import annotations

from .contracts import (
    EMBEDDING_DIMENSION,
    ChangeDecision,
    ChangeEvent,
    ChangeEventKind,
    ChangeEventSink,
    ChangeKind,
    ChunkConsistencyError,
    ChunkInspector,
    ChunkStats,
    DocumentIndexer,
    DocumentIndexingError,
    DocumentLock,
    DocumentNotFoundError,
    DocumentSnapshot,
    DocumentSnapshotSource,
    IndexAction,
    IndexingFailedError,
    IndexingPlan,
    IndexState,
    IndexStateStatus,
    IndexStateStore,
    IntegrationNotConfiguredError,
    normalize_fingerprint,
    utcnow,
)
from .adapters import FunctionDocumentIndexer, InMemoryDocumentLock
from .detection import DocumentChangeDetector, snapshot_from_state
from .notifications import (
    DocumentChangeNotifier,
    notify_document_created,
    notify_document_deleted,
    notify_document_modified,
)
from .orchestrator import DocumentIndexingOrchestrator, IndexingRunResult
from .state import (
    DEFAULT_RETRY_BACKOFF_SECONDS,
    InMemoryIndexStateStore,
    compute_next_retry_at,
    next_retry_at_from_now,
    next_retry_delay_seconds,
    pending_state,
)
from .transitions import (
    mark_failed,
    mark_inconsistent,
    mark_indexed,
    mark_retry,
    mark_running,
)

__all__ = [
    "EMBEDDING_DIMENSION",
    "DEFAULT_RETRY_BACKOFF_SECONDS",
    "ChangeDecision",
    "ChangeEvent",
    "ChangeEventKind",
    "ChangeEventSink",
    "ChangeKind",
    "ChunkConsistencyError",
    "ChunkInspector",
    "ChunkStats",
    "DocumentChangeDetector",
    "DocumentChangeNotifier",
    "DocumentIndexingOrchestrator",
    "DocumentIndexer",
    "DocumentIndexingError",
    "DocumentLock",
    "DocumentNotFoundError",
    "DocumentSnapshot",
    "DocumentSnapshotSource",
    "FunctionDocumentIndexer",
    "InMemoryDocumentLock",
    "InMemoryIndexStateStore",
    "IndexAction",
    "IndexingFailedError",
    "IndexingPlan",
    "IndexingRunResult",
    "IndexState",
    "IndexStateStatus",
    "IndexStateStore",
    "IntegrationNotConfiguredError",
    "compute_next_retry_at",
    "mark_failed",
    "mark_inconsistent",
    "mark_indexed",
    "mark_retry",
    "mark_running",
    "next_retry_at_from_now",
    "next_retry_delay_seconds",
    "normalize_fingerprint",
    "notify_document_created",
    "notify_document_deleted",
    "notify_document_modified",
    "pending_state",
    "snapshot_from_state",
    "utcnow",
]

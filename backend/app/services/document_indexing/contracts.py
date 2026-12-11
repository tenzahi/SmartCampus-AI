"""Contrats indépendants du schéma SQL pour SA-47.

Ce module ne dépend ni de PostgreSQL, ni de Redis, ni de la fonction
``index_document``. Il définit uniquement les objets métier, les décisions
de changement et les ports (Protocols) que SA-42 à SA-46 devront brancher.

Aucune table n'est créée et aucune colonne des tables partagées n'est
supposée au-delà du contrat RAG :

- ``documents.id`` existe (cible de ``document_chunks.document_id``) ;
- ``document_chunks`` respecte le DDL du PDF de coordination RAG ;
- la sémantique exacte de ``documents`` et de ``content_hash`` reste à
  confirmer par SA-42 à SA-46.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Protocol, runtime_checkable

# Dimension fixée par le contrat RAG (bge-m3 via Ollama).
EMBEDDING_DIMENSION = 1024


def utcnow() -> datetime:
    """Horodatage courant, toujours conscient du fuseau (UTC)."""

    return datetime.now(timezone.utc)


def normalize_fingerprint(value: str | None) -> str | None:
    """Normalise une empreinte optionnelle.

    Une chaîne vide ou composée uniquement d'espaces est traitée comme
    absente. La valeur n'est pas interprétée : SA-47 ne suppose pas qu'il
    s'agit du hash du document entier.
    """

    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class ChangeEventKind(str, Enum):
    """Type d'événement émis par SA-42 ou SA-44 à SA-46."""

    CREATED = "created"
    MODIFIED = "modified"
    DELETED = "deleted"


class ChangeKind(str, Enum):
    """Décision métier rendue par le détecteur SA-48."""

    NONE = "none"
    NEW = "new"
    MODIFIED = "modified"
    UNCHANGED = "unchanged"
    DELETED = "deleted"
    RECONCILE = "reconcile"
    RETRY = "retry"
    BLOCKED = "blocked"


class IndexAction(str, Enum):
    """Action technique proposée à SA-49/SA-50."""

    INDEX = "index"
    DELETE_STATE = "delete_state"
    VERIFY = "verify"
    NONE = "none"
    WAIT = "wait"
    BLOCKED = "blocked"


class IndexStateStatus(str, Enum):
    """État persistant d'indexation d'un document."""

    PENDING = "pending"
    RUNNING = "running"
    INDEXED = "indexed"
    RETRY = "retry"
    FAILED = "failed"
    DELETED = "deleted"
    INCONSISTENT = "inconsistent"


@dataclass(frozen=True)
class DocumentSnapshot:
    """Vue minimale d'un document fournie par SA-42.

    ``source_fingerprint`` est optionnel. SA-47 ne l'interprète pas : il
    compare uniquement sa valeur à celle du dernier indexage réussi. Une
    empreinte absente signifie « changement non prouvable », donc une
    réindexation de sécurité si un état existe déjà.

    Seule la suppression **physique** est représentée : la source renvoie
    ``None`` quand le document n'existe plus, et ``document_chunks`` est
    nettoyé par ``ON DELETE CASCADE``. La suppression logique n'est pas
    prise en charge tant que Rim n'a pas validé une désindexation explicite.
    Aucun fallback par horodatage n'est implémenté : le seul signal de
    modification est ``source_fingerprint`` (ou une notification explicite).
    """

    document_id: int
    source_fingerprint: str | None = None

    def __post_init__(self) -> None:
        if self.document_id <= 0:
            raise ValueError("document_id doit être strictement positif.")


@dataclass(frozen=True)
class ChunkStats:
    """Instantané de l'index d'un document, lu dans ``document_chunks``.

    Les champs correspondent au contrat RAG connu. ``indexed_fingerprint``
    est une empreinte calculée par SA-47 à partir des chunks (et non une
    colonne SQL). ``content_hash`` reste optionnel conformément au PDF.
    """

    document_id: int
    chunk_count: int
    distinct_chunk_indexes: int
    null_content_hash_count: int = 0
    null_embedding_count: int = 0
    min_embedding_dimension: int | None = None
    max_embedding_dimension: int | None = None
    indexed_fingerprint: str | None = None
    first_chunk_index: int | None = None
    last_chunk_index: int | None = None

    def __post_init__(self) -> None:
        if self.document_id <= 0:
            raise ValueError("document_id doit être strictement positif.")
        if self.chunk_count < 0:
            raise ValueError("chunk_count ne peut pas être négatif.")
        if self.distinct_chunk_indexes < 0:
            raise ValueError(
                "distinct_chunk_indexes ne peut pas être négatif."
            )
        if self.null_content_hash_count < 0:
            raise ValueError(
                "null_content_hash_count ne peut pas être négatif."
            )
        if self.null_embedding_count < 0:
            raise ValueError(
                "null_embedding_count ne peut pas être négatif."
            )
        if (
            self.min_embedding_dimension is not None
            and self.max_embedding_dimension is not None
            and self.min_embedding_dimension > self.max_embedding_dimension
        ):
            raise ValueError(
                "min_embedding_dimension ne peut pas dépasser "
                "max_embedding_dimension."
            )

    def is_consistent(
        self,
        expected_dimension: int = EMBEDDING_DIMENSION,
    ) -> bool:
        """Vérifie que l'index est complet et exploitable.

        Les ``content_hash`` NULL ne rendent pas l'index incohérent : le
        PDF les autorise. Ils sont signalés séparément par
        :meth:`has_complete_content_hashes`.
        """

        if self.chunk_count <= 0:
            return False
        if self.distinct_chunk_indexes != self.chunk_count:
            return False
        if self.null_embedding_count > 0:
            return False

        dimensions = [
            dimension
            for dimension in (
                self.min_embedding_dimension,
                self.max_embedding_dimension,
            )
            if dimension is not None
        ]
        if dimensions and any(
            dimension != expected_dimension for dimension in dimensions
        ):
            return False
        return True

    def has_complete_content_hashes(self) -> bool:
        """Indique si tous les chunks possèdent un ``content_hash``."""

        return (
            self.chunk_count > 0
            and self.null_content_hash_count == 0
        )


@dataclass
class IndexState:
    """État d'indexation non durable d'un document.

    Cet objet est indépendant du support de stockage. Il pourra être
    persisté par un adaptateur durable (table dédiée) ou, à défaut, par un
    cache reconstructible. Conformément à la décision 10, Redis seul ne
    doit pas être considéré comme une garantie de synchronisation.
    """

    document_id: int
    status: IndexStateStatus
    source_fingerprint: str | None = None
    indexed_fingerprint: str | None = None
    chunk_count: int = 0
    attempts: int = 0
    last_error: str | None = None
    next_retry_at: datetime | None = None
    updated_at: datetime = field(default_factory=utcnow)
    indexed_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.document_id <= 0:
            raise ValueError("document_id doit être strictement positif.")
        if self.chunk_count < 0:
            raise ValueError("chunk_count ne peut pas être négatif.")
        if self.attempts < 0:
            raise ValueError("attempts ne peut pas être négatif.")


@dataclass(frozen=True)
class ChangeDecision:
    """Résultat explicable du détecteur SA-48."""

    document_id: int
    change: ChangeKind
    action: IndexAction
    reason: str

    @property
    def should_index(self) -> bool:
        return self.action is IndexAction.INDEX

    @property
    def should_delete_state(self) -> bool:
        return self.action is IndexAction.DELETE_STATE

    @property
    def requires_verification(self) -> bool:
        return self.action is IndexAction.VERIFY

    @property
    def is_waiting(self) -> bool:
        return self.action is IndexAction.WAIT

    @property
    def is_blocked(self) -> bool:
        return self.action is IndexAction.BLOCKED


@dataclass(frozen=True)
class IndexingPlan:
    """Plan technique préparé pour SA-49/SA-50.

    Le plan ne déclenche aucune indexation : il expose uniquement la
    décision SA-48 et l'action à exécuter lorsque les adaptateurs réels
    seront branchés.
    """

    document_id: int
    decision: ChangeDecision

    @property
    def action(self) -> IndexAction:
        return self.decision.action


@dataclass(frozen=True)
class ChangeEvent:
    """Événement de changement émis après le commit applicatif."""

    document_id: int
    kind: ChangeEventKind
    source_fingerprint: str | None = None
    occurred_at: datetime = field(default_factory=utcnow)

    def __post_init__(self) -> None:
        if self.document_id <= 0:
            raise ValueError("document_id doit être strictement positif.")


@runtime_checkable
class ChangeEventSink(Protocol):
    """Destination des notifications de changement.

    L'implémentation durable (boîte d'envoi, table dédiée, bus) est à
    fournir. Un simple journal ou Redis ne suffit pas à garantir la
    synchronisation après redémarrage.
    """

    def publish(self, event: ChangeEvent) -> None:
        """Publie un événement. Peut lever une exception."""


@runtime_checkable
class DocumentSnapshotSource(Protocol):
    """Lecture des documents fournie par SA-42."""

    def get_snapshot(self, document_id: int) -> DocumentSnapshot | None:
        """Retourne le document ou ``None`` s'il n'existe plus."""

    def list_document_ids(
        self,
        after_id: int = 0,
        limit: int = 100,
    ) -> list[int]:
        """Liste paginée des identifiants de documents."""


@runtime_checkable
class ChunkInspector(Protocol):
    """Lecture de l'état des chunks indexés."""

    def inspect(self, document_id: int) -> ChunkStats:
        """Retourne un instantané des chunks du document."""


@runtime_checkable
class IndexStateStore(Protocol):
    """Persistance de l'état d'indexation.

    L'implémentation de production devra être durable. Les implémentations
    mémoire de ce package sont réservées aux tests et au développement.
    """

    def get(self, document_id: int) -> IndexState | None:
        """Retourne l'état ou ``None``."""

    def save(self, state: IndexState) -> None:
        """Crée ou remplace l'état."""

    def delete(self, document_id: int) -> None:
        """Supprime l'état."""

    def known_document_ids(self) -> set[int]:
        """Retourne les identifiants connus du store."""


@runtime_checkable
class DocumentIndexer(Protocol):
    """Appel à la fonction d'indexation fournie par SA-44 à SA-46.

    SA-47 ne suppose pas que cette fonction est SQL. L'adaptateur réel
    pourra appeler une fonction Python ou une fonction PostgreSQL.
    """

    def index_document(self, document_id: int) -> None:
        """Indexe un document. Doit être idempotent et atomique."""


@runtime_checkable
class DocumentLock(Protocol):
    """Verrou par document, indépendant du support (PostgreSQL, mémoire)."""

    def acquire(self, document_id: int) -> bool:
        """Tente d'acquérir le verrou. Retourne ``False`` s'il est pris."""

    def release(self, document_id: int) -> None:
        """Libère le verrou."""


class DocumentIndexingError(Exception):
    """Erreur de base du domaine d'indexation SA-47."""


class IntegrationNotConfiguredError(DocumentIndexingError):
    """Un adaptateur requis par SA-42 à SA-46 n'est pas encore branché."""


class DocumentNotFoundError(DocumentIndexingError):
    """Le document demandé n'existe plus."""


class ChunkConsistencyError(DocumentIndexingError):
    """L'index produit ne respecte pas le contrat attendu."""


class IndexingFailedError(DocumentIndexingError):
    """L'appel à la fonction d'indexation a échoué."""

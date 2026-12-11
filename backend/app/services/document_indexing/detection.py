"""SA-48 — détection des changements de documents.

Le détecteur compare trois sources :

1. l'instantané fourni par SA-42 (``DocumentSnapshotSource``) ;
2. l'empreinte des chunks réellement indexés (``ChunkInspector``) ;
3. l'état d'indexation connu (``IndexStateStore``).

Il ne lit aucune colonne non garantie par le contrat RAG. En particulier,
il ne suppose pas que ``content_hash`` représente le hash du document
entier : l'empreinte d'index est fournie par l'adaptateur qui inspecte
``document_chunks``. Si la source ne fournit aucune empreinte, une
modification non notifiée reste indétectable ; c'est une limite explicite
du contrat, pas un comportement caché.

Seule la suppression **physique** est gérée : SA-42 renvoie ``None`` quand
le document n'existe plus et ``ON DELETE CASCADE`` nettoie les chunks. La
suppression logique n'est volontairement pas implémentée : elle exigerait
une action de désindexation que Rim n'a pas encore validée.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from datetime import datetime, timezone

from .contracts import (
    ChangeDecision,
    ChangeKind,
    ChunkInspector,
    ChunkStats,
    DocumentSnapshot,
    DocumentSnapshotSource,
    IndexAction,
    IndexingPlan,
    IndexState,
    IndexStateStatus,
    IndexStateStore,
    normalize_fingerprint,
    utcnow,
)


class DocumentChangeDetector:
    """Détecteur SA-48 indépendant du schéma SQL réel.

    Toutes les dépendances sont injectées. Aucun appel à ``index_document``
    n'est effectué ici : le détecteur rend uniquement une décision.
    """

    def __init__(
        self,
        *,
        snapshots: DocumentSnapshotSource,
        chunks: ChunkInspector,
        states: IndexStateStore,
        max_attempts: int = 3,
        running_stale_after_seconds: int = 3600,
        verify_indexed_chunks: bool = False,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts doit être supérieur ou égal à 1.")
        if running_stale_after_seconds < 0:
            raise ValueError(
                "running_stale_after_seconds ne peut pas être négatif."
            )
        self._snapshots = snapshots
        self._chunks = chunks
        self._states = states
        self._max_attempts = max_attempts
        self._running_stale_after_seconds = running_stale_after_seconds
        self._verify_indexed_chunks = verify_indexed_chunks
        self._clock = clock

    # ------------------------------------------------------------------
    # API publique
    # ------------------------------------------------------------------
    def detect(self, document_id: int) -> ChangeDecision:
        """Rend la décision SA-48 pour un document donné."""

        if document_id <= 0:
            raise ValueError("document_id doit être strictement positif.")

        snapshot = self._snapshots.get_snapshot(document_id)
        state = self._states.get(document_id)

        if snapshot is None:
            return self._deleted_or_none(document_id, state)

        if state is None:
            return self._without_state(document_id)

        source_fingerprint = normalize_fingerprint(
            snapshot.source_fingerprint
        )
        known_fingerprint = normalize_fingerprint(state.source_fingerprint)

        if state.status is IndexStateStatus.DELETED:
            return self._decision(
                document_id,
                ChangeKind.NEW,
                IndexAction.INDEX,
                "document recréé après suppression",
            )

        if state.status is IndexStateStatus.RUNNING:
            if self._is_stale(state.updated_at):
                # Une reprise reste soumise au plafond global de tentatives :
                # sinon une exécution interrompue à la dernière tentative
                # relancerait un essai supplémentaire.
                if state.attempts >= self._max_attempts:
                    return self._decision(
                        document_id,
                        ChangeKind.BLOCKED,
                        IndexAction.BLOCKED,
                        "exécution interrompue et nombre maximal de "
                        "tentatives atteint",
                    )
                return self._decision(
                    document_id,
                    ChangeKind.RETRY,
                    IndexAction.INDEX,
                    "exécution interrompue : reprise autorisée",
                )
            return self._decision(
                document_id,
                ChangeKind.NONE,
                IndexAction.WAIT,
                "indexation déjà en cours",
            )

        if self._is_retryable_status(state):
            return self._retry_decision(document_id, state)

        if state.status is IndexStateStatus.PENDING:
            return self._decision(
                document_id,
                ChangeKind.NEW,
                IndexAction.INDEX,
                "document en attente d'indexation",
            )

        if state.status is IndexStateStatus.INDEXED:
            return self._indexed_decision(
                document_id,
                state,
                source_fingerprint,
                known_fingerprint,
            )

        # Statut inconnu : ne jamais bloquer silencieusement.
        return self._decision(
            document_id,
            ChangeKind.RECONCILE,
            IndexAction.VERIFY,
            f"statut d'indexation non reconnu : {state.status.value}",
        )

    def plan(self, document_id: int) -> IndexingPlan:
        """Prépare le plan transmis à SA-49/SA-50."""

        return IndexingPlan(
            document_id=document_id,
            decision=self.detect(document_id),
        )

    def detect_all(
        self,
        after_id: int = 0,
        limit: int = 100,
    ) -> list[ChangeDecision]:
        """Détecte les changements d'une page de documents source."""

        if limit < 1:
            raise ValueError("limit doit être supérieur ou égal à 1.")

        decisions: list[ChangeDecision] = []
        seen: set[int] = set()
        for document_id in self._snapshots.list_document_ids(
            after_id=after_id,
            limit=limit,
        ):
            if document_id in seen:
                continue
            seen.add(document_id)
            decisions.append(self.detect(document_id))
        return decisions

    def detect_deleted_states(
        self,
        existing_document_ids: Collection[int],
    ) -> list[ChangeDecision]:
        """Détecte les états dont le document n'existe plus.

        ``existing_document_ids`` doit contenir **tous** les identifiants
        existants. Un appel avec une page partielle produirait de faux
        supprimés.
        """

        existing = set(existing_document_ids)
        decisions: list[ChangeDecision] = []
        for document_id in sorted(
            self._states.known_document_ids() - existing
        ):
            state = self._states.get(document_id)
            if state is None or state.status is IndexStateStatus.DELETED:
                continue
            decisions.append(
                self._decision(
                    document_id,
                    ChangeKind.DELETED,
                    IndexAction.DELETE_STATE,
                    "état orphelin : document absent de la source",
                )
            )
        return decisions

    # ------------------------------------------------------------------
    # Branches de décision
    # ------------------------------------------------------------------
    def _deleted_or_none(
        self,
        document_id: int,
        state: IndexState | None,
    ) -> ChangeDecision:
        if state is None or state.status is IndexStateStatus.DELETED:
            return self._decision(
                document_id,
                ChangeKind.NONE,
                IndexAction.NONE,
                "document absent et aucun état à nettoyer",
            )
        return self._decision(
            document_id,
            ChangeKind.DELETED,
            IndexAction.DELETE_STATE,
            "document supprimé : nettoyage de l'état",
        )

    def _without_state(self, document_id: int) -> ChangeDecision:
        stats = self._chunks.inspect(document_id)
        if stats.chunk_count == 0:
            return self._decision(
                document_id,
                ChangeKind.NEW,
                IndexAction.INDEX,
                "document présent sans état ni chunk",
            )
        return self._decision(
            document_id,
            ChangeKind.RECONCILE,
            IndexAction.VERIFY,
            "chunks présents sans état d'indexation",
        )

    def _is_retryable_status(self, state: IndexState) -> bool:
        if state.status in (
            IndexStateStatus.RETRY,
            IndexStateStatus.FAILED,
            IndexStateStatus.INCONSISTENT,
        ):
            return True
        return (
            state.status is IndexStateStatus.PENDING
            and state.attempts > 0
        )

    def _retry_decision(
        self,
        document_id: int,
        state: IndexState,
    ) -> ChangeDecision:
        if state.attempts >= self._max_attempts:
            return self._decision(
                document_id,
                ChangeKind.BLOCKED,
                IndexAction.BLOCKED,
                "nombre maximal de tentatives atteint",
            )

        now = self._now()
        if state.next_retry_at is not None:
            retry_at = self._as_aware(state.next_retry_at)
            if retry_at > now:
                return self._decision(
                    document_id,
                    ChangeKind.NONE,
                    IndexAction.WAIT,
                    "prochaine tentative non échue",
                )

        return self._decision(
            document_id,
            ChangeKind.RETRY,
            IndexAction.INDEX,
            "nouvelle tentative d'indexation",
        )

    def _indexed_decision(
        self,
        document_id: int,
        state: IndexState,
        source_fingerprint: str | None,
        known_fingerprint: str | None,
    ) -> ChangeDecision:
        if source_fingerprint is not None:
            if known_fingerprint == source_fingerprint:
                return self._verify_or_unchanged(document_id, state)
            if known_fingerprint is not None:
                return self._decision(
                    document_id,
                    ChangeKind.MODIFIED,
                    IndexAction.INDEX,
                    "empreinte source différente de l'empreinte indexée",
                )
            # L'état ne connaît pas encore d'empreinte source : on vérifie
            # l'index existant avant d'en adopter une nouvelle.
            stats = self._chunks.inspect(document_id)
            if stats.chunk_count == 0:
                return self._decision(
                    document_id,
                    ChangeKind.MODIFIED,
                    IndexAction.INDEX,
                    "index vide pour un document modifié",
                )
            return self._decision(
                document_id,
                ChangeKind.RECONCILE,
                IndexAction.VERIFY,
                "empreinte source absente de l'état : vérification requise",
            )

        # La source ne fournit aucune empreinte : on ne peut comparer que
        # l'état enregistré à l'index réel.
        stats = self._chunks.inspect(document_id)
        if stats.chunk_count == 0:
            return self._decision(
                document_id,
                ChangeKind.MODIFIED,
                IndexAction.INDEX,
                "index vide",
            )
        if state.indexed_fingerprint is None:
            return self._decision(
                document_id,
                ChangeKind.RECONCILE,
                IndexAction.VERIFY,
                "empreinte d'index inconnue",
            )
        if stats.indexed_fingerprint is None:
            return self._decision(
                document_id,
                ChangeKind.RECONCILE,
                IndexAction.VERIFY,
                "empreinte des chunks indisponible",
            )
        if stats.indexed_fingerprint == state.indexed_fingerprint:
            return self._decision(
                document_id,
                ChangeKind.UNCHANGED,
                IndexAction.NONE,
                "index identique à l'état enregistré",
            )
        return self._decision(
            document_id,
            ChangeKind.MODIFIED,
            IndexAction.INDEX,
            "chunks différents de l'état enregistré",
        )

    def _verify_or_unchanged(
        self,
        document_id: int,
        state: IndexState,
    ) -> ChangeDecision:
        if not self._verify_indexed_chunks:
            return self._decision(
                document_id,
                ChangeKind.UNCHANGED,
                IndexAction.NONE,
                "empreinte source inchangée",
            )

        stats = self._chunks.inspect(document_id)
        if self._index_matches(state, stats):
            return self._decision(
                document_id,
                ChangeKind.UNCHANGED,
                IndexAction.NONE,
                "empreinte source et index inchangés",
            )
        if stats.chunk_count == 0:
            return self._decision(
                document_id,
                ChangeKind.MODIFIED,
                IndexAction.INDEX,
                "index vide malgré une empreinte source inchangée",
            )
        return self._decision(
            document_id,
            ChangeKind.RECONCILE,
            IndexAction.VERIFY,
            "index incohérent avec l'empreinte enregistrée",
        )

    # ------------------------------------------------------------------
    # Utilitaires
    # ------------------------------------------------------------------
    def _index_matches(self, state: IndexState, stats: ChunkStats) -> bool:
        if stats.chunk_count <= 0:
            return False
        if state.chunk_count and stats.chunk_count != state.chunk_count:
            return False
        if state.indexed_fingerprint is None:
            return False
        if stats.indexed_fingerprint is None:
            return False
        return stats.indexed_fingerprint == state.indexed_fingerprint

    def _is_stale(self, updated_at: datetime) -> bool:
        age = self._now() - self._as_aware(updated_at)
        return age.total_seconds() >= self._running_stale_after_seconds

    def _now(self) -> datetime:
        return self._as_aware(self._clock())

    @staticmethod
    def _as_aware(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    @staticmethod
    def _decision(
        document_id: int,
        change: ChangeKind,
        action: IndexAction,
        reason: str,
    ) -> ChangeDecision:
        return ChangeDecision(
            document_id=document_id,
            change=change,
            action=action,
            reason=reason,
        )


def snapshot_from_state(
    document_id: int,
    state: IndexState | None,
) -> DocumentSnapshot | None:
    """Construit un instantané minimal à partir d'un état connu.

    Utilisé uniquement par les tests et les outils de diagnostic quand
    aucune source réelle n'est branchée. Ne remplace pas SA-42.
    """

    if state is None:
        return None
    return DocumentSnapshot(
        document_id=document_id,
        source_fingerprint=state.source_fingerprint,
    )

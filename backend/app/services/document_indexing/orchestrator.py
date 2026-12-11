"""Orchestrateur SA-49/SA-50 (execution pure, sans adaptateur Rim).

Ce module applique les decisions produites par ``DocumentChangeDetector`` en
s'appuyant uniquement sur les Protocols existants. Il ne connait ni PostgreSQL,
ni Redis, ni Ollama, ni le schema documentaire de Rim.

Garanties delimitees volontairement :
- pas de garantie d'atomicite globale (indexation + mise a jour d'etat) ;
- pas de suppression logique ;
- pas de reindexation automatique sur ``VERIFY`` (politique conservatrice).
- la re-verification du snapshot apres lock (``INDEX`` et ``VERIFY``) reduit
  le TOCTOU mais ne supprime pas toute course si le document est supprime
  pendant l'indexation ; cette garantie necessite une coordination avec le
  mecanisme reel de suppression Rim ;
- le plafond de tentatives est revalide sous verrou, car une decision
  ``INDEX``/``VERIFY`` peut etre obsolete (file d'attente, worker concurrent).
- le backoff (``next_retry_at``) est aussi revalide sous verrou ;
- ``VERIFY`` ne reconcilie pas une empreinte source qui a change depuis
  l'etat connu, afin de ne pas associer de nouveaux chunks a l'ancienne
  source ni perdre une modification.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from .contracts import (
    ChangeDecision,
    ChangeEvent,
    ChangeKind,
    ChunkInspector,
    DocumentIndexer,
    DocumentLock,
    DocumentSnapshotSource,
    IndexAction,
    IndexState,
    IndexStateStatus,
    IndexStateStore,
    normalize_fingerprint,
    utcnow,
)
from .detection import DocumentChangeDetector
from .state import DEFAULT_RETRY_BACKOFF_SECONDS
from .transitions import (
    mark_failed,
    mark_inconsistent,
    mark_indexed,
    mark_retry,
    mark_running,
)


@dataclass(frozen=True)
class IndexingRunResult:
    """Resultat explicite d'une execution SA-49/SA-50."""

    document_id: int
    change: ChangeKind
    action: IndexAction
    outcome: str
    reason: str
    state: IndexState | None = None
    error: str | None = None

    @property
    def indexed(self) -> bool:
        return self.outcome == "indexed"


class DocumentIndexingOrchestrator:
    """Execute les actions SA-49/SA-50 en fonction des decisions SA-48."""

    def __init__(
        self,
        *,
        snapshots: DocumentSnapshotSource,
        chunks: ChunkInspector,
        states: IndexStateStore,
        indexer: DocumentIndexer,
        lock: DocumentLock,
        detector: DocumentChangeDetector | None = None,
        clock: Callable[[], datetime] = utcnow,
        max_attempts: int = 3,
        retry_backoff_seconds: tuple[int, ...] = DEFAULT_RETRY_BACKOFF_SECONDS,
        verify_indexed_chunks: bool = False,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts doit etre superieur ou egal a 1.")
        self._snapshots = snapshots
        self._chunks = chunks
        self._states = states
        self._indexer = indexer
        self._lock = lock
        self._clock = clock
        self._max_attempts = max_attempts
        self._retry_backoff_seconds = retry_backoff_seconds
        self._detector = detector or DocumentChangeDetector(
            snapshots=snapshots,
            chunks=chunks,
            states=states,
            max_attempts=max_attempts,
            verify_indexed_chunks=verify_indexed_chunks,
            clock=clock,
        )

    def process_document(self, document_id: int) -> IndexingRunResult:
        """Detecte puis applique l'action pour un document."""

        decision = self._detector.detect(document_id)
        return self.process_decision(decision)

    def process_event(self, event: ChangeEvent) -> IndexingRunResult:
        """Point de branchement futur pour un consumer d'evenements."""

        return self.process_document(event.document_id)

    def process_decision(self, decision: ChangeDecision) -> IndexingRunResult:
        """Applique une decision deja calculee.

        Utile pour les tests et pour un futur worker qui separerait detection
        et execution.
        """

        if decision.action is IndexAction.NONE:
            return self._result(decision, "skipped")
        if decision.action is IndexAction.WAIT:
            return self._result(decision, "waiting")
        if decision.action is IndexAction.BLOCKED:
            return self._result(decision, "blocked")
        if decision.action is IndexAction.DELETE_STATE:
            return self._apply_delete_state(decision)
        if decision.action is IndexAction.INDEX:
            return self._apply_index(decision)
        if decision.action is IndexAction.VERIFY:
            return self._apply_verify(decision)
        return self._result(decision, "unsupported_action")

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _apply_delete_state(self, decision: ChangeDecision) -> IndexingRunResult:
        if not self._lock.acquire(decision.document_id):
            return self._result(decision, "locked")
        main_exc: Exception | None = None
        try:
            # Re-verification post-lock : ne pas supprimer l'etat d'un document
            # recree entre la detection et l'execution.
            if self._snapshots.get_snapshot(decision.document_id) is not None:
                return self._result(
                    decision,
                    "stale_snapshot",
                    state=self._states.get(decision.document_id),
                )
            self._states.delete(decision.document_id)
            return self._result(decision, "deleted_state", state=None)
        except Exception as exc:
            main_exc = exc
            raise
        finally:
            self._release_lock(decision.document_id, main_exc)

    def _apply_index(self, decision: ChangeDecision) -> IndexingRunResult:
        snapshot = self._snapshots.get_snapshot(decision.document_id)
        if snapshot is None:
            # Suppression physique detectee avant prise de verrou.
            return self._apply_delete_state(
                ChangeDecision(
                    document_id=decision.document_id,
                    change=ChangeKind.DELETED,
                    action=IndexAction.DELETE_STATE,
                    reason="document absent avant indexation (suppression physique)",
                )
            )

        if not self._lock.acquire(decision.document_id):
            return self._result(decision, "locked")

        main_exc: Exception | None = None
        try:
            # Re-verification apres lock (limite TOCTOU): si le document a ete
            # supprime physiquement entre le premier read et le lock, on nettoie
            # seulement l'etat local sans appeler l'indexeur. Cette seconde
            # lecture ne couvre pas une suppression pendant index_document().
            locked_snapshot = self._snapshots.get_snapshot(decision.document_id)
            if locked_snapshot is None:
                self._states.delete(decision.document_id)
                return self._result(
                    ChangeDecision(
                        document_id=decision.document_id,
                        change=ChangeKind.DELETED,
                        action=IndexAction.DELETE_STATE,
                        reason="document absent apres verrouillage (suppression physique)",
                    ),
                    "deleted_state",
                    state=None,
                )

            previous = self._states.get(decision.document_id)
            # Une decision INDEX peut etre obsolete (file d'attente, worker
            # concurrent) : sous verrou, on refuse tout essai au-dela du
            # plafond configure et on respecte le backoff encore en cours.
            if self._attempts_exhausted(previous):
                return self._result(decision, "blocked", state=previous)
            if self._should_wait_for_retry(previous):
                return self._result(decision, "waiting", state=previous)

            source_fingerprint = normalize_fingerprint(locked_snapshot.source_fingerprint)
            now = self._now()
            running = mark_running(
                decision.document_id,
                previous=previous,
                source_fingerprint=source_fingerprint,
                now=now,
            )
            # Erreur de persistance: propagation explicite (pas de classification indexation).
            self._states.save(running)

            try:
                self._indexer.index_document(decision.document_id)
            except Exception as exc:
                return self._record_processing_failure(
                    decision,
                    previous=running,
                    source_fingerprint=source_fingerprint,
                    error=self._error_message(exc),
                )

            try:
                stats = self._chunks.inspect(decision.document_id)
            except Exception as exc:
                return self._record_processing_failure(
                    decision,
                    previous=running,
                    source_fingerprint=source_fingerprint,
                    error=self._error_message(exc),
                )

            if not stats.is_consistent():
                error = (
                    "indexation terminee mais chunks incoherents: "
                    f"count={stats.chunk_count}, distinct={stats.distinct_chunk_indexes}, "
                    f"null_embeddings={stats.null_embedding_count}"
                )
                inconsistent = mark_inconsistent(
                    decision.document_id,
                    previous=running,
                    source_fingerprint=source_fingerprint,
                    indexed_fingerprint=stats.indexed_fingerprint,
                    chunk_count=stats.chunk_count,
                    error=error,
                    now=self._now(),
                    backoff=self._retry_backoff_seconds,
                    max_attempts=self._max_attempts,
                )
                self._states.save(inconsistent)
                outcome = "failed" if inconsistent.status.value == "failed" else "inconsistent"
                return self._result(decision, outcome, state=inconsistent, error=error)

            indexed = mark_indexed(
                decision.document_id,
                previous=running,
                source_fingerprint=source_fingerprint,
                indexed_fingerprint=stats.indexed_fingerprint,
                chunk_count=stats.chunk_count,
                now=self._now(),
            )
            self._states.save(indexed)
            return self._result(decision, "indexed", state=indexed)
        except Exception as exc:
            main_exc = exc
            raise
        finally:
            self._release_lock(decision.document_id, main_exc)

    def _apply_verify(self, decision: ChangeDecision) -> IndexingRunResult:
        """Politique conservatrice: jamais de reindexation automatique."""

        if not self._lock.acquire(decision.document_id):
            return self._result(decision, "locked")

        main_exc: Exception | None = None
        try:
            # Meme garde post-lock que pour INDEX : VERIFY ne doit pas
            # reconcilier un document supprime physiquement entre la detection
            # et l'execution.
            locked_snapshot = self._snapshots.get_snapshot(decision.document_id)
            if locked_snapshot is None:
                self._states.delete(decision.document_id)
                return self._result(
                    ChangeDecision(
                        document_id=decision.document_id,
                        change=ChangeKind.DELETED,
                        action=IndexAction.DELETE_STATE,
                        reason="document absent apres verrouillage (suppression physique)",
                    ),
                    "deleted_state",
                    state=None,
                )

            previous = self._states.get(decision.document_id)
            if self._attempts_exhausted(previous):
                return self._result(decision, "blocked", state=previous)
            if self._should_wait_for_retry(previous):
                return self._result(decision, "waiting", state=previous)

            source_fingerprint = normalize_fingerprint(locked_snapshot.source_fingerprint)
            # Si l'empreinte source a change depuis l'etat connu, les chunks
            # inspectes ne correspondent pas necessairement a la nouvelle
            # source. On ne reconcilie pas : la detection suivante produira
            # MODIFIED/INDEX au lieu d'un faux INDEXED.
            if (
                previous is not None
                and normalize_fingerprint(previous.source_fingerprint) is not None
                and source_fingerprint is not None
                and normalize_fingerprint(previous.source_fingerprint) != source_fingerprint
            ):
                return self._result(decision, "stale_snapshot", state=previous)

            now = self._now()

            try:
                stats = self._chunks.inspect(decision.document_id)
            except Exception as exc:
                return self._record_processing_failure(
                    decision,
                    previous=previous,
                    source_fingerprint=source_fingerprint,
                    error=self._error_message(exc),
                    consume_attempt=True,
                )

            if stats.is_consistent() and normalize_fingerprint(stats.indexed_fingerprint):
                reconciled = mark_indexed(
                    decision.document_id,
                    previous=previous,
                    source_fingerprint=source_fingerprint,
                    indexed_fingerprint=stats.indexed_fingerprint,
                    chunk_count=stats.chunk_count,
                    now=now,
                )
                self._states.save(reconciled)
                return self._result(decision, "reconciled", state=reconciled)

            error = (
                "verification requise: index absent ou incoherent "
                f"(count={stats.chunk_count}, distinct={stats.distinct_chunk_indexes}, "
                f"null_embeddings={stats.null_embedding_count}, fingerprint={stats.indexed_fingerprint!r})"
            )
            inconsistent = mark_inconsistent(
                decision.document_id,
                previous=previous,
                source_fingerprint=source_fingerprint,
                indexed_fingerprint=stats.indexed_fingerprint,
                chunk_count=stats.chunk_count,
                error=error,
                now=now,
                backoff=self._retry_backoff_seconds,
                max_attempts=self._max_attempts,
                consume_attempt=True,
            )
            self._states.save(inconsistent)
            outcome = "failed" if inconsistent.status.value == "failed" else "verify_inconsistent"
            return self._result(decision, outcome, state=inconsistent, error=error)
        except Exception as exc:
            main_exc = exc
            raise
        finally:
            self._release_lock(decision.document_id, main_exc)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _record_processing_failure(
        self,
        decision: ChangeDecision,
        *,
        previous: IndexState | None,
        source_fingerprint: str | None,
        error: str,
        consume_attempt: bool = False,
    ) -> IndexingRunResult:
        """Enregistre un echec de traitement (indexation/inspection).

        L'erreur de persistance d'etat n'est pas avalee: elle se propage.
        """

        failed_state = self._failure_state(
            decision.document_id,
            previous=previous,
            source_fingerprint=source_fingerprint,
            error=error,
            consume_attempt=consume_attempt,
        )
        self._states.save(failed_state)
        outcome = "failed" if failed_state.status.value == "failed" else "retry_scheduled"
        return self._result(decision, outcome, state=failed_state, error=error)

    def _failure_state(
        self,
        document_id: int,
        *,
        previous: IndexState | None,
        source_fingerprint: str | None,
        error: str,
        consume_attempt: bool = False,
    ) -> IndexState:
        now = self._now()
        attempts_after = (previous.attempts if previous is not None else 0) + (
            1 if consume_attempt else 0
        )
        if attempts_after >= self._max_attempts:
            return mark_failed(
                document_id,
                previous=IndexState(
                    document_id=document_id,
                    status=previous.status if previous else IndexStateStatus.PENDING,
                    source_fingerprint=normalize_fingerprint(source_fingerprint)
                    or (previous.source_fingerprint if previous else None),
                    indexed_fingerprint=previous.indexed_fingerprint if previous else None,
                    chunk_count=previous.chunk_count if previous else 0,
                    attempts=attempts_after,
                    last_error=previous.last_error if previous else None,
                    next_retry_at=previous.next_retry_at if previous else None,
                    updated_at=previous.updated_at if previous else now,
                    indexed_at=previous.indexed_at if previous else None,
                ) if previous is not None or consume_attempt else previous,
                source_fingerprint=source_fingerprint,
                error=error,
                now=now,
            )
        if consume_attempt:
            # Pour VERIFY, on consomme explicitement une tentative de verification.
            base = previous
            if base is None:
                base = IndexState(
                    document_id=document_id,
                    status=IndexStateStatus.INCONSISTENT,
                    source_fingerprint=normalize_fingerprint(source_fingerprint),
                    attempts=0,
                )
            base = IndexState(
                document_id=base.document_id,
                status=base.status,
                source_fingerprint=normalize_fingerprint(source_fingerprint)
                or base.source_fingerprint,
                indexed_fingerprint=base.indexed_fingerprint,
                chunk_count=base.chunk_count,
                attempts=base.attempts + 1,
                last_error=base.last_error,
                next_retry_at=base.next_retry_at,
                updated_at=base.updated_at,
                indexed_at=base.indexed_at,
            )
            return mark_retry(
                document_id,
                previous=base,
                source_fingerprint=source_fingerprint,
                error=error,
                now=now,
                backoff=self._retry_backoff_seconds,
            )
        return mark_retry(
            document_id,
            previous=previous,
            source_fingerprint=source_fingerprint,
            error=error,
            now=now,
            backoff=self._retry_backoff_seconds,
        )

    def _release_lock(self, document_id: int, main_exc: Exception | None) -> None:
        try:
            self._lock.release(document_id)
        except Exception as release_exc:
            if main_exc is None:
                raise
            # Ne pas masquer l'erreur principale; on attache l'erreur de release.
            main_exc.__notes__ = [*getattr(main_exc, "__notes__", []), f"lock release failed: {release_exc!r}"]
            return

    def _attempts_exhausted(self, state: IndexState | None) -> bool:
        """Indique si aucun essai supplementaire n'est autorise.

        Les etats ``INDEXED`` (succes) et ``DELETED`` (document recree) ne
        sont pas concernes : leur compteur ne represente pas des echecs en
        attente de reprise.
        """

        if state is None:
            return False
        if state.status in (
            IndexStateStatus.INDEXED,
            IndexStateStatus.DELETED,
        ):
            return False
        return state.attempts >= self._max_attempts

    def _should_wait_for_retry(self, state: IndexState | None) -> bool:
        """Indique si le backoff en cours n'est pas encore echu.

        Les etats ``INDEXED`` et ``DELETED`` ne portent pas de backoff ;
        ``next_retry_at`` y est ignore.
        """

        if state is None or state.next_retry_at is None:
            return False
        if state.status in (
            IndexStateStatus.INDEXED,
            IndexStateStatus.DELETED,
        ):
            return False
        return self._as_aware(state.next_retry_at) > self._now()

    @staticmethod
    def _as_aware(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    def _now(self) -> datetime:
        return self._clock()

    @staticmethod
    def _error_message(exc: Exception) -> str:
        message = str(exc).strip()
        if message:
            return f"{type(exc).__name__}: {message}"
        return type(exc).__name__

    @staticmethod
    def _result(
        decision: ChangeDecision,
        outcome: str,
        *,
        state: IndexState | None = None,
        error: str | None = None,
    ) -> IndexingRunResult:
        return IndexingRunResult(
            document_id=decision.document_id,
            change=decision.change,
            action=decision.action,
            outcome=outcome,
            reason=decision.reason,
            state=state,
            error=error,
        )

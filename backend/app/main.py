
import logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.programmes import router as programmes_router
from app.api.routes.tarifs import router as tarifs_router
from app.api.routes.health import router as health_router
from app.api.routes.formations import router as formations_router
from app.api.routes.specialites import router as specialites_router
from app.api.routes.programmes_pedagogiques import router as programmes_pedagogiques_router
from app.api.routes.matieres import router as matieres_router
from app.api.routes.conditions_admission import router as conditions_admission_router
from app.api.routes.auth import admin_router, users_router, router as auth_router
from app.api.routes.chat_sessions import router as chat_sessions_router
from app.api.routes.chat import router as chat_router
from app.api.routes.conversations import router as conversations_router
from app.api.routes.feedbacks import router as feedbacks_router
from app.api.routes.feedback_analysis import router as feedback_analysis_router
from app.api.routes.feedback_analytics import router as feedback_analytics_router
from app.api.routes.documents import router as documents_router
from app.api.routes.equivalences import router as equivalences_router
from app.api.routes.preinscriptions import router as preinscriptions_router
from app.api.routes.appointments import router as appointments_router
from app.api.routes.companion import router as companion_router
from app.api.routes.evaluation_criteria import router as evaluation_criteria_router
from app.api.routes.interview_evaluation import router as interview_evaluation_router
from app.api.routes.interview_candidate_report import router as interview_candidate_report_router
from app.api.routes.orientation import router as orientation_router
from app.api.routes.interview_question import router as interview_question_router
from app.api.routes.interview_session import router as interview_session_router
from app.api.routes.agent_tools import router as agent_tools_router
from app.api.routes.candidate_notifications import router as candidate_notifications_router

import asyncio
import logging
import threading
from concurrent.futures import Future
from contextlib import asynccontextmanager
from typing import Optional

from app.core.environment import is_production
from app.core.exceptions import (
    SmartCampusException,
    smartcampus_exception_handler
)
from app.services.llm_client import warm_up_model
from app.core.database import engine
from app.db.session import SessionLocal


# ----------------------------------------------------------------------
# Worker d'indexation SA-47 (périodique, non-bloquant)
# ----------------------------------------------------------------------
class DocumentIndexingWorker:
    """Worker périodique qui traite les documents en attente d'indexation.

    - Découvre les documents via DocumentSnapshotSource.list_document_ids
    - Traite chaque document avec orchestrator.process_document(doc_id) dans un thread
    - Utilise le verrou PostgreSQL existant (PostgresAdvisoryDocumentLock)
    - Crée/ferme ses propres sessions SQLAlchemy par document
    - Gère les erreurs par document sans arrêter le worker
    - Arrêt gracieux : stoppe la planification, attend les traitements actifs (timeout)
    """

    def __init__(
        self,
        *,
        interval_seconds: float = 30.0,
        batch_size: int = 10,
        shutdown_timeout_seconds: float = 30.0,
        max_attempts: int = 3,
    ) -> None:
        if interval_seconds <= 0:
            raise ValueError("interval_seconds doit être > 0")
        if batch_size <= 0:
            raise ValueError("batch_size doit être > 0")
        if shutdown_timeout_seconds <= 0:
            raise ValueError("shutdown_timeout_seconds doit être > 0")
        if max_attempts < 1:
            raise ValueError("max_attempts doit être >= 1")

        self._interval = interval_seconds
        self._batch_size = batch_size
        self._shutdown_timeout = shutdown_timeout_seconds
        self._max_attempts = max_attempts

        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._shutdown_event = asyncio.Event()

        # Adaptateurs (initialisés au démarrage)
        self._snapshot_source = None
        self._orchestrator = None
        self._executor = None
        self._state_store = None

        # Pour injection de dépendances en tests
        self._init_adapters_called = False

        # Suivi des tâches en cours pour l'arrêt gracieux
        self._inflight_tasks: set[asyncio.Task] = set()

    def _init_adapters(self) -> None:
        """Initialise les adaptateurs Rim réels (PostgreSQL, Ollama, etc.).

        Cette méthode est appelée une seule fois au démarrage du worker.
        Elle peut être remplacée (monkeypatch) en tests pour injecter des fakes.
        """
        if self._init_adapters_called:
            return

        # Import tardif pour éviter les dépendances circulaires
        from app.services.document_indexing import (
            DocumentChangeDetector,
            DocumentIndexingOrchestrator,
            InMemoryIndexStateStore,
        )
        from app.services.document_indexing.rim_integration import (
            RimDocumentSnapshotSource,
            RimChunkInspector,
            RimDocumentIndexer,
            PostgresAdvisoryDocumentLock,
        )

        # Les composants SA-47 lisent le schema Rim via des sessions issues de
        # ``SessionLocal`` ; le verrou consultatif PostgreSQL exige lui un
        # ``Engine`` (il conserve une connexion dediee par document verrouille).
        session_factory = SessionLocal

        self._snapshot_source = RimDocumentSnapshotSource(session_factory)
        self._chunk_inspector = RimChunkInspector(session_factory)
        self._indexer = RimDocumentIndexer(session_factory)
        self._lock = PostgresAdvisoryDocumentLock(engine)
        self._state_store = InMemoryIndexStateStore()

        self._detector = DocumentChangeDetector(
            snapshots=self._snapshot_source,
            chunks=self._chunk_inspector,
            states=self._state_store,
            max_attempts=self._max_attempts,
        )

        self._orchestrator = DocumentIndexingOrchestrator(
            snapshots=self._snapshot_source,
            chunks=self._chunk_inspector,
            states=self._state_store,
            indexer=self._indexer,
            lock=self._lock,
            detector=self._detector,
            max_attempts=self._max_attempts,
        )

        self._init_adapters_called = True

    async def start(self) -> None:
        """Démarre le worker."""
        if self._running:
            return

        # Initialiser les adaptateurs si pas déjà fait (tests injectent avant start)
        if not self._init_adapters_called:
            self._init_adapters()

        self._running = True
        self._shutdown_event.clear()
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        """Arrête le worker gracieusement.

        - Signale l'arrêt (stoppe la planification)
        - Attend la fin des traitements en cours (avec timeout)
        - Nettoie la tâche
        """
        if not self._running:
            return

        self._running = False
        self._shutdown_event.set()

        # Attendre les tâches en cours (traitement de documents)
        if self._inflight_tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*self._inflight_tasks, return_exceptions=True),
                    timeout=self._shutdown_timeout,
                )
            except asyncio.TimeoutError:
                logging.warning(
                    f"Timeout d'arrêt du worker après {self._shutdown_timeout}s "
                    f"({len(self._inflight_tasks)} traitements en cours non terminés)"
                )

        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=self._shutdown_timeout)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                logging.warning(
                    f"Timeout d'arrêt du worker après {self._shutdown_timeout}s "
                    f"(boucle principale non terminée)"
                )
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
            self._task = None

    async def _run_loop(self) -> None:
        """Boucle principale du worker."""
        while self._running:
            try:
                # Attendre l'intervalle ou signal d'arrêt
                try:
                    await asyncio.wait_for(
                        self._shutdown_event.wait(),
                        timeout=self._interval
                    )
                    # Shutdown signalé
                    break
                except asyncio.TimeoutError:
                    # Intervalle écoulé, continuer le traitement
                    pass

                if not self._running:
                    break

                await self._process_batch()

            except Exception as e:
                logging.exception(f"Erreur inattendue dans le worker d'indexation : {e}")
                # Éviter boucle serrée en cas d'erreur persistante
                await asyncio.sleep(1.0)

    async def _process_batch(self) -> None:
        """Traite un lot de documents en paginant à travers tous les documents.

        Nettoie également les états orphelins (documents présents dans le
        store d'état mais absents de la source de snapshots, i.e. supprimés).
        """
        if self._snapshot_source is None or self._orchestrator is None:
            logging.warning("Worker d'indexation : adaptateurs non initialisés")
            return

        after_id = 0
        processed_ids: set[int] = set()
        while self._running:
            try:
                doc_ids = self._snapshot_source.list_document_ids(
                    after_id=after_id, limit=self._batch_size
                )
            except Exception as e:
                logging.exception(f"Erreur list_document_ids : {e}")
                return

            if not doc_ids:
                break

            for doc_id in doc_ids:
                processed_ids.add(doc_id)

                try:
                    # Traiter dans un thread pour ne pas bloquer la boucle d'événements
                    loop = asyncio.get_event_loop()
                    task = loop.run_in_executor(
                        None, self._orchestrator.process_document, doc_id
                    )
                    self._inflight_tasks.add(task)
                    task.add_done_callback(self._inflight_tasks.discard)
                    await task
                except asyncio.CancelledError:
                    # Arrêt demandé : ne pas traiter le reste du lot
                    break
                except Exception as e:
                    logging.exception(f"Erreur traitement document {doc_id} : {e}")
                    # Continuer avec le document suivant

            # Pagination: le dernier ID traité devient le after_id pour la page suivante
            after_id = doc_ids[-1]

        # Nettoyage des états orphelins : documents présents dans le store
        # d'état mais absents de la source de snapshots (supprimés physiquement).
        if self._state_store is not None:
            known_ids = self._state_store.known_document_ids()
            orphans = known_ids - processed_ids
            for orphan_id in orphans:
                try:
                    # Vérifier que l'état orphelin est vraiment absent du snapshot source
                    if self._snapshot_source.get_snapshot(orphan_id) is None:
                        self._state_store.delete(orphan_id)
                except Exception as e:
                    logging.exception(
                        f"Erreur nettoyage orphelin document {orphan_id} : {e}"
                    )


# Instance globale pour le lifespan
_indexing_worker: Optional[DocumentIndexingWorker] = None


def get_indexing_worker() -> Optional[DocumentIndexingWorker]:
    """Retourne l'instance globale du worker (pour tests/diagnostics)."""
    return _indexing_worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gestion du cycle de vie de l'application."""
    global _indexing_worker

    # Charge le modèle LLM en arrière-plan dès le démarrage.
    threading.Thread(target=warm_up_model, daemon=True).start()

    # Démarre le worker d'indexation SA-47
    _indexing_worker = DocumentIndexingWorker(
        interval_seconds=30.0,
        batch_size=10,
        shutdown_timeout_seconds=30.0,
        max_attempts=3,
    )
    await _indexing_worker.start()
    logging.info("Worker d'indexation SA-47 démarré")

    try:
        yield
    finally:
        # Arrêt gracieux du worker
        if _indexing_worker is not None:
            await _indexing_worker.stop()
            logging.info("Worker d'indexation SA-47 arrêté")


app = FastAPI(
    title="SmartCampus AI API",
    description="API backend de la plateforme SmartCampus AI",
    version="1.0.0",
    lifespan=lifespan,
)

# Configuration CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://192.168.100.77:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Gestion des exceptions personnalisées
app.add_exception_handler(
    SmartCampusException,
    smartcampus_exception_handler
)

# Route principale
@app.get("/")
def root():
    return {
        "message": "Bienvenue sur SmartCampus AI API",
        "status": "running"
    }


# Enregistrement des routes
app.include_router(health_router)

if not is_production():
    # Route de diagnostic uniquement disponible hors production.
    from app.api.routes.test_errors import router as test_errors_router
    app.include_router(test_errors_router)

app.include_router(programmes_router)
app.include_router(tarifs_router)
app.include_router(formations_router)
app.include_router(specialites_router)
app.include_router(programmes_pedagogiques_router)
app.include_router(matieres_router)
app.include_router(conditions_admission_router)

# Authentification
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(users_router)

# EPIC 23 : sessions visiteurs et mémoire conversationnelle
app.include_router(chat_sessions_router)
app.include_router(chat_router)
app.include_router(conversations_router)
app.include_router(feedbacks_router)
app.include_router(feedback_analysis_router)
app.include_router(feedback_analytics_router)
app.include_router(documents_router)
app.include_router(equivalences_router)
app.include_router(preinscriptions_router)
app.include_router(appointments_router)
app.include_router(companion_router)
app.include_router(agent_tools_router)   # SA-67 : réglages des outils de l'agent

# SA-77 : évaluation d'entretiens (préfixe natif /api/interview)
app.include_router(evaluation_criteria_router)
app.include_router(interview_question_router)
app.include_router(interview_session_router)
app.include_router(interview_evaluation_router)
app.include_router(interview_candidate_report_router)
app.include_router(orientation_router)
app.include_router(candidate_notifications_router)  # Innovation : notifications intelligentes

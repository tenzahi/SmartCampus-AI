from typing import List

from fastapi import APIRouter, Depends, Query, status

from app.api.routes._service_call import call_service
from app.core.dependencies import catalogue_writer
from app.schemas.interview_evaluation import (
    CompetencyReportRead,
    EvaluationWorkspaceRead,
    InterviewEvaluationCreate,
    InterviewEvaluationRead,
    InterviewEvaluationSummary,
    PendingEvaluationRead,
)
from app.services.interview_evaluation_service import (
    InterviewEvaluationService,
)

router = APIRouter(
    prefix="/api/interview",
    tags=["interview-evaluation"],
)


@router.get(
    "/evaluations/pending",
    response_model=List[PendingEvaluationRead],
    summary="Lister les entretiens terminés en attente d'évaluation",
)
def list_pending_evaluations(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    _user: object = Depends(catalogue_writer),
):
    """Lister les entretiens terminés qui n'ont pas encore été évalués.

    Réservé aux responsables NAU et aux administrateurs."""
    return call_service(
        lambda: InterviewEvaluationService.list_pending(
            skip=skip, limit=limit
        ),
        "Erreur inattendue lors de la lecture des entretiens à évaluer.",
    )


@router.get(
    "/evaluations",
    response_model=List[InterviewEvaluationSummary],
    summary="Lister les évaluations existantes",
)
def list_evaluations(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    _user: object = Depends(catalogue_writer),
):
    """Lister les évaluations. Un responsable ne voit que ses évaluations,
    un administrateur voit toutes les évaluations."""
    evaluator_id = None if getattr(_user, "role", None) == "admin" else _user.id
    return call_service(
        lambda: InterviewEvaluationService.list_evaluations(
            evaluator_id=evaluator_id, skip=skip, limit=limit
        ),
        "Erreur inattendue lors de la lecture des évaluations.",
    )


@router.get(
    "/evaluations/session/{session_id}",
    response_model=EvaluationWorkspaceRead,
    summary="Récupérer un entretien pour l'évaluation",
)
def get_evaluation_workspace(
    session_id: int,
    _user: object = Depends(catalogue_writer),
):
    """Retourner les réponses du candidat et les critères d'évaluation.

    Seul un entretien terminé est éligible."""
    return call_service(
        lambda: InterviewEvaluationService.get_workspace(session_id),
        "Erreur inattendue lors de la lecture de l'entretien à évaluer.",
    )


@router.post(
    "/evaluations/session/{session_id}",
    response_model=InterviewEvaluationRead,
    status_code=status.HTTP_201_CREATED,
    summary="Créer et enregistrer une évaluation d'entretien",
)
def create_evaluation(
    session_id: int,
    payload: InterviewEvaluationCreate,
    _user: object = Depends(catalogue_writer),
):
    """Évaluer chaque critère actif et générer le rapport de compétences.

    La décision finale d'admission reste humaine : aucune acceptation ni
    rejet automatique n'est effectué par ce service."""
    return call_service(
        lambda: InterviewEvaluationService.create_evaluation(
            session_id=session_id,
            evaluator=_user,
            payload=payload.model_dump(),
        ),
        "Erreur inattendue lors de l'enregistrement de l'évaluation.",
    )


@router.get(
    "/evaluations/{evaluation_id}",
    response_model=InterviewEvaluationRead,
    summary="Récupérer une évaluation par ID",
)
def get_evaluation(
    evaluation_id: int,
    _user: object = Depends(catalogue_writer),
):
    """Récupérer une évaluation. Accessible à son auteur ou à un admin."""
    return call_service(
        lambda: InterviewEvaluationService.get_evaluation(
            evaluation_id, _user
        ),
        "Erreur inattendue lors de la lecture de l'évaluation.",
    )


@router.get(
    "/reports/session/{session_id}",
    response_model=CompetencyReportRead,
    summary="Récupérer le rapport de compétences d'un entretien",
)
def get_report_by_session(
    session_id: int,
    _user: object = Depends(catalogue_writer),
):
    """Récupérer le rapport persisté pour une session d'entretien."""
    return call_service(
        lambda: InterviewEvaluationService.get_report_by_session(
            session_id, _user
        ),
        "Erreur inattendue lors de la lecture du rapport de compétences.",
    )


@router.get(
    "/reports/{report_id}",
    response_model=CompetencyReportRead,
    summary="Récupérer un rapport de compétences par ID",
)
def get_report(
    report_id: int,
    _user: object = Depends(catalogue_writer),
):
    """Récupérer un rapport de compétences par son identifiant."""
    return call_service(
        lambda: InterviewEvaluationService.get_report(report_id, _user),
        "Erreur inattendue lors de la lecture du rapport de compétences.",
    )

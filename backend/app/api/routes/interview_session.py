from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse

from app.api.routes._service_call import call_service
from app.core.dependencies import require_candidate
from app.schemas.interview_session import InterviewSessionRead, InterviewSessionWithQuestion
from app.schemas.interview_answer import InterviewAnswerCreate
from app.services.interview_service import InterviewRepository

router = APIRouter(
    prefix="/api/interview",
    tags=["interview-session"],
)


@router.post(
    "/session",
    response_model=InterviewSessionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Créer une session d'entretien",
)
def create_interview_session(
    _user: object = Depends(require_candidate),
):
    """Créer une nouvelle session d'entretien pour le candidat connecté.

    Réservé aux candidats."""
    return call_service(
        lambda: InterviewRepository.create_session(_user.id),
        "Erreur inattendue lors de la création de la session d'entretien.",
    )


@router.get(
    "/session/{session_id}",
    response_model=InterviewSessionWithQuestion,
    summary="Récupérer une session d'entretien",
)
def get_interview_session(
    session_id: int,
    _user: object = Depends(require_candidate),
):
    """Récupérer une session d'entretien avec sa question courante.

    Réservé au candidat propriétaire de la session."""
    return call_service(
        lambda: InterviewRepository.get_session_with_current_question(session_id, _user.id),
        "Erreur inattendue lors de la récupération de la session d'entretien.",
    )


@router.post(
    "/session/{session_id}/answers",
    summary="Soumettre une réponse à une question",
)
def submit_interview_answer(
    session_id: int,
    payload: InterviewAnswerCreate,
    _user: object = Depends(require_candidate),
):
    """Soumettre une réponse à la question courante de la session.

    Réservé au candidat propriétaire de la session."""
    return call_service(
        lambda: InterviewRepository.submit_answer(
            session_id,
            _user.id,
            payload.question_id,
            payload.answer_text
        ),
        "Erreur inattendue lors de l'enregistrement de la réponse.",
    )

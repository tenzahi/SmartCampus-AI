from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from app.api.routes._service_call import call_service
from app.core.dependencies import (
    catalogue_writer,
    get_current_user,
    require_admin,
)
from app.core.exceptions import SmartCampusException
from app.schemas.interview_question import (
    InterviewQuestionCreate,
    InterviewQuestionUpdate,
    InterviewQuestionRead,
)
from app.services.question_bank_service import QuestionBankService

router = APIRouter(
    prefix="/api/interview",
    tags=["interview-question"],
)


@router.get(
    "/questions",
    response_model=List[InterviewQuestionRead],
    summary="Lister les questions d'entretien",
)
def list_questions(
    active: bool = Query(default=True, description="Ne retourner que les questions actives"),
    category: Optional[str] = Query(default=None, description="Filtrer par catégorie"),
    q: Optional[str] = Query(
        default=None,
        description="Recherche sur le texte de la question",
    ),
    skip: int = Query(default=0, ge=0, description="Nombre d'enregistrements à sauter (>= 0)"),
    limit: int = Query(default=100, ge=1, le=500, description="Nombre maximum d'enregistrements à retourner (>= 1)"),
    _user: object = Depends(get_current_user),
):
    """Lister les questions d'entretien avec filtres optionnels.

    Accessible à tout utilisateur authentifié : les candidats consultent les
    questions, les responsables NAU et administrateurs les administrent."""
    staff_access = getattr(_user, "role", None) in {"admin", "responsable_nau"}
    return call_service(
        lambda: QuestionBankService.list_questions(
            active_only=active if staff_access else True,
            category=category,
            q=q,
            skip=skip,
            limit=limit,
        ),
        "Erreur inattendue lors de la lecture des questions d'entretien.",
    )


@router.get(
    "/questions/{question_id}",
    response_model=InterviewQuestionRead,
    summary="Récupérer une question d'entretien par ID",
)
def get_question(
    question_id: int,
    _user: object = Depends(get_current_user),
):
    """Récupérer une question d'entretien par son ID."""
    def load_question():
        question = QuestionBankService.get_question(question_id)
        if (
            question is not None
            and getattr(_user, "role", None) == "candidate"
            and not question["is_active"]
        ):
            raise SmartCampusException(
                message="Question d'entretien introuvable.",
                status_code=404,
            )
        return question

    return call_service(
        load_question,
        "Erreur inattendue lors de la lecture de la question d'entretien.",
    )


@router.post(
    "/questions",
    response_model=InterviewQuestionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Créer une question d'entretien",
)
def create_question(
    payload: InterviewQuestionCreate,
    _user: object = Depends(catalogue_writer),
):
    """Créer une nouvelle question d'entretien.

    Réservé aux responsables NAU ou administrateurs.
    Les candidats ne peuvent pas créer de questions."""
    return call_service(
        lambda: QuestionBankService.create_question(
            payload.model_dump(exclude_unset=False)
        ),
        "Erreur inattendue lors de la création de la question d'entretien.",
    )


@router.put(
    "/questions/{question_id}",
    response_model=InterviewQuestionRead,
    summary="Mettre à jour une question d'entretien",
)
def update_question(
    question_id: int,
    payload: InterviewQuestionUpdate,
    _user: object = Depends(catalogue_writer),
):
    """Mettre à jour une question d'entretien existante.

    Réservé aux responsables NAU ou administrateurs."""
    return call_service(
        lambda: QuestionBankService.update_question(
            question_id,
            **payload.model_dump(exclude_unset=True),
        ),
        "Erreur inattendue lors de la mise à jour de la question d'entretien.",
    )


@router.patch(
    "/questions/{question_id}/toggle-active",
    response_model=InterviewQuestionRead,
    summary="Activer/désactiver une question d'entretien",
)
def toggle_question_active(
    question_id: int,
    _user: object = Depends(catalogue_writer),
):
    """Activer ou désactiver une question d'entretien.

    Réservé aux responsables NAU ou administrateurs."""
    return call_service(
        lambda: QuestionBankService.toggle_active(question_id),
        "Erreur inattendue lors du changement d'état de la question d'entretien.",
    )


@router.delete(
    "/questions/{question_id}",
    summary="Supprimer une question d'entretien (soft delete)",
    status_code=status.HTTP_200_OK,
)
def delete_question(
    question_id: int,
    _user: object = Depends(require_admin),
):
    """Supprimer une question d'entretien (désactivation douce).

    Au lieu de supprimer définitivement, la question est désactivée
    pour éviter les références orphelines vers des answers d'entretien.

    Réservé aux administrateurs."""
    return call_service(
        lambda: QuestionBankService.delete_question(question_id),
        "Erreur inattendue lors de la suppression de la question d'entretien.",
    )

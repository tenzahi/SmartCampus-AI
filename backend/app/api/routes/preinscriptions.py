from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.api.routes._service_call import call_service
from app.core.dependencies import require_candidate, require_responsable_nau
from app.db.models import User
from app.db.session import get_db
from app.schemas.preinscription import (
    PreinscriptionCreate,
    PreinscriptionDecision,
    PreinscriptionRead,
    PreinscriptionReviewDetailRead,
    PreinscriptionStatus,
    PreinscriptionUpdate,
)
from app.services.preinscription_service import PreinscriptionService


router = APIRouter(prefix="/api/preinscriptions", tags=["preinscriptions"])


@router.get(
    "/review",
    response_model=list[PreinscriptionRead],
    summary="Lister les préinscriptions à examiner",
)
def list_preinscriptions_for_review(
    status_filter: PreinscriptionStatus | None = Query(default="submitted"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: PreinscriptionService.list_for_reviewer(
            db,
            current_user,
            status_filter,
            skip,
            limit,
        ),
        "Erreur inattendue lors de la lecture des préinscriptions.",
    )


@router.put(
    "/review/{preinscription_id}/decision",
    response_model=PreinscriptionRead,
    summary="Enregistrer une décision sur une préinscription",
)
def decide_preinscription(
    payload: PreinscriptionDecision,
    preinscription_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: PreinscriptionService.decide(
            db,
            current_user,
            preinscription_id,
            payload.decision,
            payload.comment,
        ),
        "Erreur inattendue lors de l'enregistrement de la décision.",
    )


@router.get(
    "/review/{preinscription_id}",
    response_model=PreinscriptionReviewDetailRead,
    summary="Consulter le détail d'une préinscription à examiner",
)
def get_preinscription_for_review(
    preinscription_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: PreinscriptionService.get_for_reviewer(
            db,
            current_user,
            preinscription_id,
        ),
        "Erreur inattendue lors de la lecture du détail de la préinscription.",
    )


@router.post(
    "",
    response_model=PreinscriptionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un brouillon de préinscription",
)
def create_preinscription(
    payload: PreinscriptionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: PreinscriptionService.create_draft(
            db,
            current_user.id,
            payload,
        ),
        "Erreur inattendue lors de la création de la préinscription.",
    )


@router.get(
    "",
    response_model=list[PreinscriptionRead],
    summary="Lister les préinscriptions du candidat",
)
def list_preinscriptions(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: PreinscriptionService.list_for_user(db, current_user.id),
        "Erreur inattendue lors de la lecture des préinscriptions.",
    )


@router.get(
    "/{preinscription_id}",
    response_model=PreinscriptionRead,
    summary="Consulter une préinscription du candidat",
)
def get_preinscription(
    preinscription_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: PreinscriptionService.get_for_user(
            db,
            preinscription_id,
            current_user.id,
        ),
        "Erreur inattendue lors de la lecture de la préinscription.",
    )


@router.patch(
    "/{preinscription_id}",
    response_model=PreinscriptionRead,
    summary="Modifier un brouillon de préinscription",
)
def update_preinscription(
    payload: PreinscriptionUpdate,
    preinscription_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: PreinscriptionService.update_draft(
            db,
            preinscription_id,
            current_user.id,
            payload,
        ),
        "Erreur inattendue lors de la mise à jour de la préinscription.",
    )


@router.post(
    "/{preinscription_id}/submit",
    response_model=PreinscriptionRead,
    summary="Soumettre une préinscription",
)
def submit_preinscription(
    preinscription_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: PreinscriptionService.submit(
            db,
            preinscription_id,
            current_user.id,
        ),
        "Erreur inattendue lors de la soumission de la préinscription.",
    )

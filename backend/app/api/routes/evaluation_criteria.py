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
from app.schemas.evaluation_criteria import (
    EvaluationCriteriaCreate,
    EvaluationCriteriaUpdate,
    EvaluationCriteriaRead,
)
from app.services.evaluation_criteria_service import EvaluationCriteriaService

router = APIRouter(
    prefix="/api/interview",
    tags=["interview-criteria"],
)


@router.get(
    "/criteria",
    response_model=List[EvaluationCriteriaRead],
    summary="Lister les critères d'évaluation",
)
def list_criteria(
    active: bool = Query(default=True, description="Ne retourner que les critères actifs"),
    q: Optional[str] = Query(
        default=None,
        description="Recherche sur le nom ou la description",
    ),
    skip: int = Query(default=0, ge=0, description="Nombre d'enregistrements à sauter (>= 0)"),
    limit: int = Query(default=100, ge=1, le=500, description="Nombre maximum d'enregistrements à retourner (>= 1)"),
    _user: object = Depends(get_current_user),
):
    """Lister les critères d'évaluation avec filtres optionnels.

    Accessible à tout utilisateur authentifié : les candidats consultent les
    critères, les responsables NAU et administrateurs les administrent."""
    staff_access = getattr(_user, "role", None) in {"admin", "responsable_nau"}
    return call_service(
        lambda: EvaluationCriteriaService.list_criteria(
            active_only=active if staff_access else True,
            q=q,
            skip=skip,
            limit=limit,
        ),
        "Erreur inattendue lors de la lecture des critères d'évaluation.",
    )


@router.get(
    "/criteria/{criteria_id}",
    response_model=EvaluationCriteriaRead,
    summary="Récupérer un critère d'évaluation par ID",
)
def get_criteria(
    criteria_id: int,
    _user: object = Depends(get_current_user),
):
    """Récupérer un critère d'évaluation par son ID."""
    def load_criteria():
        criteria = EvaluationCriteriaService.get_criteria(criteria_id)
        if (
            criteria is not None
            and getattr(_user, "role", None) == "candidate"
            and not criteria["is_active"]
        ):
            raise SmartCampusException(
                message="Critère d'évaluation introuvable.",
                status_code=404,
            )
        return criteria

    return call_service(
        load_criteria,
        "Erreur inattendue lors de la lecture du critère d'évaluation.",
    )


@router.post(
    "/criteria",
    response_model=EvaluationCriteriaRead,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un critère d'évaluation",
)
def create_criteria(
    payload: EvaluationCriteriaCreate,
    _user: object = Depends(catalogue_writer),
):
    """Créer un nouveau critère d'évaluation.

    Réservé aux responsables NAU ou administrateurs.
    Les candidats ne peuvent pas créer de critères."""
    return call_service(
        lambda: EvaluationCriteriaService.create_criteria(
            payload.model_dump(exclude_unset=False)
        ),
        "Erreur inattendue lors de la création du critère d'évaluation.",
    )


@router.put(
    "/criteria/{criteria_id}",
    response_model=EvaluationCriteriaRead,
    summary="Mettre à jour un critère d'évaluation",
)
def update_criteria(
    criteria_id: int,
    payload: EvaluationCriteriaUpdate,
    _user: object = Depends(catalogue_writer),
):
    """Mettre à jour un critère d'évaluation existant.

    Réservé aux responsables NAU ou administrateurs."""
    return call_service(
        lambda: EvaluationCriteriaService.update_criteria(
            criteria_id,
            **payload.model_dump(exclude_unset=True),
        ),
        "Erreur inattendue lors de la mise à jour du critère d'évaluation.",
    )


@router.patch(
    "/criteria/{criteria_id}/toggle-active",
    response_model=EvaluationCriteriaRead,
    summary="Activer/désactiver un critère d'évaluation",
)
def toggle_criteria_active(
    criteria_id: int,
    _user: object = Depends(catalogue_writer),
):
    """Activer ou désactiver un critère d'évaluation.

    Réservé aux responsables NAU ou administrateurs."""
    return call_service(
        lambda: EvaluationCriteriaService.toggle_active(criteria_id),
        "Erreur inattendue lors du changement d'état du critère d'évaluation.",
    )


@router.delete(
    "/criteria/{criteria_id}",
    summary="Supprimer un critère d'évaluation (soft delete)",
    status_code=status.HTTP_200_OK,
)
def delete_criteria(
    criteria_id: int,
    _user: object = Depends(require_admin),
):
    """Supprimer un critère d'évaluation (désactivation douce).

    Au lieu de supprimer définitivement, le critère est désactivé
    pour éviter les références orphelines vers des evaluation_results.

    Réservé aux administrateurs."""
    return call_service(
        lambda: EvaluationCriteriaService.delete_criteria(criteria_id),
        "Erreur inattendue lors de la suppression du critère d'évaluation.",
    )

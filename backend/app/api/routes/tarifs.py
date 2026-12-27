from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.routes._service_call import call_service
from app.core.database import engine
from app.core.dependencies import catalogue_writer
from app.db.session import get_db
from app.schemas.tarif import TarifCreate, TarifRead, TarifUpdate
from app.services.tarif_service import TarifService

router = APIRouter()


@router.get("/tarifs")
def liste_tarifs():
    """
    Retourne uniquement les tarifs :
    - actifs
    - publiés
    - actuellement valides
    """

    with engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT
                    id,
                    programme_id,
                    programme_pedagogique_id,
                    montant,
                    devise,
                    type_frais,
                    description,
                    annee_academique,
                    modalite_paiement,
                    statut_publication,
                    date_debut_validite,
                    date_fin_validite
                FROM tarifs
                WHERE actif = TRUE
                  AND statut_publication = 'publie'
                  AND (
                      date_debut_validite IS NULL
                      OR date_debut_validite <= CURRENT_DATE
                  )
                  AND (
                      date_fin_validite IS NULL
                      OR date_fin_validite >= CURRENT_DATE
                  )
                ORDER BY id
            """)
        ).mappings().all()

    return [dict(row) for row in rows]


# --- Administration (SA-96) : responsable NAU et admin ---


@router.get("/api/tarifs", response_model=list[TarifRead], tags=["tarifs"])
def list_tarifs_admin(
    programme_id: int | None = Query(default=None, ge=1),
    q: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _user: object = Depends(catalogue_writer),
):
    """Liste tous les tarifs, y compris brouillons, archives et expirés."""
    return call_service(
        lambda: TarifService.list(
            {"programme_id": programme_id}, q=q, skip=skip, limit=limit, db=db
        ),
        "Erreur inattendue lors de la lecture des tarifs.",
    )


@router.post(
    "/api/tarifs",
    response_model=TarifRead,
    status_code=status.HTTP_201_CREATED,
    tags=["tarifs"],
)
def create_tarif(
    payload: TarifCreate,
    _user: object = Depends(catalogue_writer),
):
    return call_service(
        lambda: TarifService.create(payload.model_dump()),
        "Erreur inattendue lors de la création du tarif.",
    )


@router.put("/api/tarifs/{tarif_id}", response_model=TarifRead, tags=["tarifs"])
def update_tarif(
    tarif_id: int,
    payload: TarifUpdate,
    _user: object = Depends(catalogue_writer),
):
    return call_service(
        lambda: TarifService.update(
            tarif_id, payload.model_dump(exclude_unset=True)
        ),
        "Erreur inattendue lors de la mise à jour du tarif.",
    )


@router.delete("/api/tarifs/{tarif_id}", tags=["tarifs"])
def delete_tarif(
    tarif_id: int,
    _user: object = Depends(catalogue_writer),
):
    return call_service(
        lambda: TarifService.delete(tarif_id),
        "Erreur inattendue lors de la suppression du tarif.",
    )

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.api.routes._service_call import call_service
from app.core.dependencies import require_candidate, require_responsable_nau
from app.db.models import Appointment, AppointmentSlot, User
from app.db.session import get_db
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentRead,
    CandidateAppointmentRead,
    AppointmentSlotCreate,
    AppointmentSlotRead,
    AppointmentSlotUpdate,
    AppointmentStatus,
    ResponsableAppointmentRead,
)
from app.services.appointment_service import AppointmentService


router = APIRouter(prefix="/api/appointments", tags=["appointments"])


def _candidate_appointment_read(
    db: Session,
    appointment: Appointment,
) -> CandidateAppointmentRead:
    slot = db.get(AppointmentSlot, appointment.slot_id)
    if slot is None:
        raise HTTPException(status_code=404, detail="Créneau introuvable.")
    return CandidateAppointmentRead(
        **AppointmentRead.model_validate(appointment).model_dump(),
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        location=slot.location,
    )


@router.post(
    "/slots",
    response_model=AppointmentSlotRead,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un créneau de rendez-vous",
)
def create_appointment_slot(
    payload: AppointmentSlotCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: AppointmentService.create_slot(db, current_user, payload),
        "Erreur inattendue lors de la création du créneau.",
    )


@router.get(
    "/slots/available",
    response_model=list[AppointmentSlotRead],
    summary="Lister les créneaux disponibles",
)
def list_available_slots(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: AppointmentService.list_available_slots(db),
        "Erreur inattendue lors de la lecture des créneaux disponibles.",
    )


@router.get(
    "/review",
    response_model=list[AppointmentSlotRead],
    summary="Lister les créneaux du responsable",
)
def list_responsable_slots(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: AppointmentService.list_slots_for_responsable(db, current_user),
        "Erreur inattendue lors de la lecture des créneaux.",
    )


@router.patch(
    "/review/slots/{slot_id}",
    response_model=AppointmentSlotRead,
    summary="Modifier ou désactiver un créneau du responsable",
)
def update_responsable_slot(
    payload: AppointmentSlotUpdate,
    slot_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: AppointmentService.update_slot(db, current_user, slot_id, payload),
        "Erreur inattendue lors de la mise à jour du créneau.",
    )


@router.put(
    "/review/{appointment_id}/confirm",
    response_model=AppointmentRead,
    summary="Confirmer un rendez-vous",
)
def confirm_appointment(
    appointment_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: AppointmentService.confirm_appointment(
            db,
            current_user,
            appointment_id,
        ),
        "Erreur inattendue lors de la confirmation du rendez-vous.",
    )


@router.put(
    "/review/{appointment_id}/cancel",
    response_model=AppointmentRead,
    summary="Annuler un rendez-vous en tant que responsable",
)
def cancel_appointment_by_responsable(
    appointment_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: AppointmentService.cancel_appointment(
            db,
            current_user,
            appointment_id,
        ),
        "Erreur inattendue lors de l'annulation du rendez-vous.",
    )


@router.get(
    "/review/appointments",
    response_model=list[ResponsableAppointmentRead],
    summary="Lister les rendez-vous du Responsable NAU",
)
def list_responsable_appointments(
    status_filter: AppointmentStatus | None = Query(default=None, alias="status"),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: AppointmentService.list_appointments_for_responsable(
            db, current_user, status_filter, date_from, date_to
        ),
        "Erreur inattendue lors de la lecture des rendez-vous.",
    )


@router.post(
    "",
    response_model=AppointmentRead,
    status_code=status.HTTP_201_CREATED,
    summary="Réserver un créneau de rendez-vous",
)
def book_appointment(
    payload: AppointmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: AppointmentService.book_slot(db, current_user.id, payload),
        "Erreur inattendue lors de la réservation du créneau.",
    )


@router.get(
    "",
    response_model=list[CandidateAppointmentRead],
    summary="Lister les rendez-vous du candidat",
)
def list_candidate_appointments(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: [
            _candidate_appointment_read(db, appointment)
            for appointment in AppointmentService.list_for_candidate(
                db,
                current_user.id,
            )
        ],
        "Erreur inattendue lors de la lecture des rendez-vous.",
    )


@router.get(
    "/{appointment_id}",
    response_model=CandidateAppointmentRead,
    summary="Consulter un rendez-vous du candidat",
)
def get_candidate_appointment(
    appointment_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: _candidate_appointment_read(
            db,
            AppointmentService.get_for_candidate(
                db,
                appointment_id,
                current_user.id,
            ),
        ),
        "Erreur inattendue lors de la lecture du rendez-vous.",
    )


@router.post(
    "/{appointment_id}/cancel",
    response_model=AppointmentRead,
    summary="Annuler un rendez-vous en tant que candidat",
)
def cancel_appointment_by_candidate(
    appointment_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: AppointmentService.cancel_by_candidate(
            db,
            appointment_id,
            current_user.id,
        ),
        "Erreur inattendue lors de l'annulation du rendez-vous.",
    )

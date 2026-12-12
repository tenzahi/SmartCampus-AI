import logging
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import SmartCampusException
from app.db.models import Appointment, AppointmentSlot, User
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentSlotCreate,
    AppointmentSlotUpdate,
    AppointmentStatus,
)


logger = logging.getLogger(__name__)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class AppointmentService:
    @staticmethod
    def create_slot(
        db: Session,
        responsable: User,
        payload: AppointmentSlotCreate,
    ) -> AppointmentSlot:
        if responsable.role != "responsable_nau":
            raise SmartCampusException(
                message="Accès réservé aux responsables autorisés.",
                status_code=403,
            )

        now = datetime.now(timezone.utc)
        starts_at = _as_utc(payload.starts_at)
        ends_at = _as_utc(payload.ends_at)
        if starts_at <= now:
            raise SmartCampusException(
                message="Un créneau ne peut pas être créé dans le passé.",
                status_code=422,
            )

        slot = AppointmentSlot(
            responsable_user_id=responsable.id,
            starts_at=starts_at,
            ends_at=ends_at,
            location=payload.location,
            is_available=True,
        )
        db.add(slot)
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de la création d'un créneau.")
            raise SmartCampusException(
                message="Erreur base de données lors de la création du créneau.",
                status_code=500,
            ) from exc
        db.refresh(slot)
        return slot

    @staticmethod
    def list_slots_for_responsable(
        db: Session,
        responsable: User,
    ) -> list[AppointmentSlot]:
        if responsable.role != "responsable_nau":
            raise SmartCampusException(
                message="Accès réservé aux responsables autorisés.",
                status_code=403,
            )
        statement = (
            select(AppointmentSlot)
            .where(AppointmentSlot.responsable_user_id == responsable.id)
            .order_by(AppointmentSlot.starts_at.asc())
        )
        return list(db.scalars(statement).all())

    @staticmethod
    def update_slot(
        db: Session,
        responsable: User,
        slot_id: int,
        payload: AppointmentSlotUpdate,
    ) -> AppointmentSlot:
        if responsable.role != "responsable_nau":
            raise SmartCampusException(
                message="Accès réservé aux responsables autorisés.",
                status_code=403,
            )
        slot = db.scalar(
            select(AppointmentSlot).where(
                AppointmentSlot.id == slot_id,
                AppointmentSlot.responsable_user_id == responsable.id,
            )
        )
        if slot is None:
            raise SmartCampusException("Créneau introuvable.", status_code=404)

        active_appointment = db.scalar(
            select(Appointment)
            .where(
                Appointment.slot_id == slot.id,
                Appointment.status.in_(("pending", "confirmed")),
            )
            .limit(1)
        )
        if active_appointment is not None:
            raise SmartCampusException(
                "Un créneau réservé ne peut plus être modifié ou désactivé.",
                status_code=409,
            )

        starts_at = _as_utc(payload.starts_at) if payload.starts_at else slot.starts_at
        ends_at = _as_utc(payload.ends_at) if payload.ends_at else slot.ends_at
        if ends_at <= starts_at:
            raise SmartCampusException(
                "La date de fin doit être postérieure à la date de début.",
                status_code=422,
            )
        if starts_at <= datetime.now(timezone.utc):
            raise SmartCampusException(
                "Un créneau ne peut pas être placé dans le passé.",
                status_code=422,
            )

        if "starts_at" in payload.model_fields_set:
            slot.starts_at = starts_at
        if "ends_at" in payload.model_fields_set:
            slot.ends_at = ends_at
        if "location" in payload.model_fields_set:
            slot.location = payload.location
        if "is_available" in payload.model_fields_set:
            slot.is_available = bool(payload.is_available)
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de la mise à jour du créneau.")
            raise SmartCampusException(
                "Erreur base de données lors de la mise à jour du créneau.",
                status_code=500,
            ) from exc
        db.refresh(slot)
        return slot

    @staticmethod
    def list_appointments_for_responsable(
        db: Session,
        responsable: User,
        status_filter: AppointmentStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[dict]:
        if responsable.role != "responsable_nau":
            raise SmartCampusException(
                message="Accès réservé aux responsables autorisés.",
                status_code=403,
            )
        statement = (
            select(Appointment, AppointmentSlot, User)
            .join(AppointmentSlot, AppointmentSlot.id == Appointment.slot_id)
            .join(User, User.id == Appointment.candidate_user_id)
            .where(AppointmentSlot.responsable_user_id == responsable.id)
            .order_by(Appointment.created_at.desc(), Appointment.id.desc())
        )
        if status_filter is not None:
            statement = statement.where(Appointment.status == status_filter)
        if date_from is not None:
            statement = statement.where(AppointmentSlot.starts_at >= _as_utc(date_from))
        if date_to is not None:
            statement = statement.where(AppointmentSlot.starts_at <= _as_utc(date_to))
        return [
            {
                "id": appointment.id,
                "slot_id": appointment.slot_id,
                "candidate_user_id": appointment.candidate_user_id,
                "status": appointment.status,
                "notes": appointment.notes,
                "cancelled_at": appointment.cancelled_at,
                "created_at": appointment.created_at,
                "updated_at": appointment.updated_at,
                "starts_at": slot.starts_at,
                "ends_at": slot.ends_at,
                "location": slot.location,
                "candidate_name": candidate.full_name or candidate.email,
                "candidate_email": candidate.email,
            }
            for appointment, slot, candidate in db.execute(statement).all()
        ]

    @staticmethod
    def _get_for_responsable(
        db: Session,
        responsable: User,
        appointment_id: int,
    ) -> Appointment:
        if responsable.role != "responsable_nau":
            raise SmartCampusException(
                message="Accès réservé aux responsables autorisés.",
                status_code=403,
            )
        appointment = db.scalar(
            select(Appointment)
            .join(AppointmentSlot, AppointmentSlot.id == Appointment.slot_id)
            .where(
                Appointment.id == appointment_id,
                AppointmentSlot.responsable_user_id == responsable.id,
            )
        )
        if appointment is None:
            raise SmartCampusException(
                message="Rendez-vous introuvable.",
                status_code=404,
            )
        return appointment

    @staticmethod
    def list_available_slots(db: Session) -> list[AppointmentSlot]:
        now = datetime.now(timezone.utc)
        statement = (
            select(AppointmentSlot)
            .where(
                AppointmentSlot.is_available.is_(True),
                AppointmentSlot.starts_at > now,
            )
            .order_by(AppointmentSlot.starts_at.asc())
        )
        return list(db.scalars(statement).all())

    @staticmethod
    def book_slot(
        db: Session,
        candidate_user_id: int,
        payload: AppointmentCreate,
    ) -> Appointment:
        now = datetime.now(timezone.utc)
        slot = db.scalar(
            select(AppointmentSlot)
            .where(AppointmentSlot.id == payload.slot_id)
            .with_for_update()
        )
        if slot is None:
            raise SmartCampusException(
                message="Créneau introuvable.",
                status_code=404,
            )
        if _as_utc(slot.starts_at) <= now:
            raise SmartCampusException(
                message="Impossible de réserver un créneau passé.",
                status_code=422,
            )
        if not slot.is_available:
            raise SmartCampusException(
                message="Ce créneau est déjà réservé.",
                status_code=409,
            )

        slot.is_available = False
        appointment = Appointment(
            slot_id=slot.id,
            candidate_user_id=candidate_user_id,
            status="pending",
            notes=payload.notes,
        )
        db.add(appointment)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise SmartCampusException(
                message="Ce créneau est déjà réservé.",
                status_code=409,
            ) from exc
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de la réservation du créneau.")
            raise SmartCampusException(
                message="Erreur base de données lors de la réservation.",
                status_code=500,
            ) from exc
        db.refresh(appointment)
        return appointment

    @staticmethod
    def list_for_candidate(
        db: Session,
        candidate_user_id: int,
    ) -> list[Appointment]:
        statement = (
            select(Appointment)
            .where(Appointment.candidate_user_id == candidate_user_id)
            .order_by(Appointment.created_at.desc(), Appointment.id.desc())
        )
        return list(db.scalars(statement).all())

    @staticmethod
    def get_for_candidate(
        db: Session,
        appointment_id: int,
        candidate_user_id: int,
    ) -> Appointment:
        statement = select(Appointment).where(
            Appointment.id == appointment_id,
            Appointment.candidate_user_id == candidate_user_id,
        )
        appointment = db.scalar(statement)
        if appointment is None:
            raise SmartCampusException(
                message="Rendez-vous introuvable.",
                status_code=404,
            )
        return appointment

    @staticmethod
    def confirm_appointment(
        db: Session,
        responsable: User,
        appointment_id: int,
    ) -> Appointment:
        if responsable.role != "responsable_nau":
            raise SmartCampusException(
                message="Accès réservé aux responsables autorisés.",
                status_code=403,
            )
        appointment = AppointmentService._get_for_responsable(
            db, responsable, appointment_id
        )
        if appointment is None:
            raise SmartCampusException(
                message="Rendez-vous introuvable.",
                status_code=404,
            )
        if appointment.status != "pending":
            raise SmartCampusException(
                message="Seul un rendez-vous en attente peut être confirmé.",
                status_code=409,
            )
        appointment.status = "confirmed"
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de la confirmation du rendez-vous.")
            raise SmartCampusException(
                message="Erreur base de données lors de la confirmation.",
                status_code=500,
            ) from exc
        db.refresh(appointment)
        return appointment

    @staticmethod
    def _cancel(db: Session, appointment: Appointment) -> Appointment:
        if appointment.status == "cancelled":
            raise SmartCampusException(
                message="Ce rendez-vous est déjà annulé.",
                status_code=409,
            )
        appointment.status = "cancelled"
        appointment.cancelled_at = datetime.now(timezone.utc)
        slot = db.get(AppointmentSlot, appointment.slot_id)
        if slot is not None:
            slot.is_available = True
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de l'annulation du rendez-vous.")
            raise SmartCampusException(
                message="Erreur base de données lors de l'annulation.",
                status_code=500,
            ) from exc
        db.refresh(appointment)
        return appointment

    @staticmethod
    def cancel_appointment(
        db: Session,
        responsable: User,
        appointment_id: int,
    ) -> Appointment:
        if responsable.role != "responsable_nau":
            raise SmartCampusException(
                message="Accès réservé aux responsables autorisés.",
                status_code=403,
            )
        appointment = AppointmentService._get_for_responsable(
            db, responsable, appointment_id
        )
        if appointment is None:
            raise SmartCampusException(
                message="Rendez-vous introuvable.",
                status_code=404,
            )
        return AppointmentService._cancel(db, appointment)

    @staticmethod
    def cancel_by_candidate(
        db: Session,
        appointment_id: int,
        candidate_user_id: int,
    ) -> Appointment:
        appointment = AppointmentService.get_for_candidate(
            db,
            appointment_id,
            candidate_user_id,
        )
        return AppointmentService._cancel(db, appointment)

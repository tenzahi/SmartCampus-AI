from datetime import datetime, timedelta, timezone

import pytest

from app.core.exceptions import SmartCampusException
from app.db.models import User
from app.schemas.appointment import AppointmentCreate, AppointmentSlotCreate
from app.services.appointment_service import AppointmentService


def _create_user(db, email: str, role: str) -> User:
    user = User(
        email=email,
        password_hash="hashed",
        full_name="Test User",
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_create_slot_in_past_rejected(sqlite_sessions):
    with sqlite_sessions() as db:
        resp = _create_user(db, "resp-past@example.com", "responsable_nau")
        now = datetime.now(timezone.utc)
        with pytest.raises(SmartCampusException) as exc:
            AppointmentService.create_slot(
                db,
                resp,
                AppointmentSlotCreate(
                    starts_at=now - timedelta(hours=2),
                    ends_at=now - timedelta(hours=1),
                ),
            )
        assert exc.value.status_code == 422


def test_book_confirm_cancel_and_rebook_slot(sqlite_sessions):
    with sqlite_sessions() as db:
        resp = _create_user(db, "resp-appt@example.com", "responsable_nau")
        cand1 = _create_user(db, "cand1-appt@example.com", "candidate")
        cand2 = _create_user(db, "cand2-appt@example.com", "candidate")
        start = datetime.now(timezone.utc) + timedelta(days=1)
        slot = AppointmentService.create_slot(
            db,
            resp,
            AppointmentSlotCreate(
                starts_at=start,
                ends_at=start + timedelta(minutes=30),
                location="Salle B12",
            ),
        )
        assert slot.is_available is True

        appt = AppointmentService.book_slot(
            db,
            cand1.id,
            AppointmentCreate(slot_id=slot.id, notes="Entretien"),
        )
        assert appt.status == "pending"

        # Double réservation -> 409
        with pytest.raises(SmartCampusException) as exc_dup:
            AppointmentService.book_slot(
                db,
                cand2.id,
                AppointmentCreate(slot_id=slot.id),
            )
        assert exc_dup.value.status_code == 409

        confirmed = AppointmentService.confirm_appointment(db, resp, appt.id)
        assert confirmed.status == "confirmed"

        # Annulation par le candidat -> libère le créneau
        cancelled = AppointmentService.cancel_by_candidate(db, appt.id, cand1.id)
        assert cancelled.status == "cancelled"
        assert cancelled.cancelled_at is not None

        # Confirmation d'un rendez-vous annulé -> 409
        with pytest.raises(SmartCampusException) as exc_conf:
            AppointmentService.confirm_appointment(db, resp, appt.id)
        assert exc_conf.value.status_code == 409

        # Le créneau redevenu disponible peut être réservé par cand2
        rebooked = AppointmentService.book_slot(
            db,
            cand2.id,
            AppointmentCreate(slot_id=slot.id),
        )
        assert rebooked.status == "pending"
        assert rebooked.candidate_user_id == cand2.id

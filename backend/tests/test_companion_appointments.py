from datetime import datetime, timedelta, timezone

import pytest

from app.core.exceptions import SmartCampusException
from app.db.models import Appointment, AppointmentSlot, Message, User
from app.schemas.companion_agent import CompanionChatRequest
from app.services.companion_agent_service import CompanionAgentService
from tests.test_companion_agent_service import MemoryRedis


def _create_user(db, email: str, role: str = "candidate") -> User:
    user = User(
        email=email,
        full_name="Test User",
        password_hash="x",
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _create_slot(db, responsable_id: int, offset_hours: int = 24, available: bool = True) -> AppointmentSlot:
    start = datetime.now(timezone.utc) + timedelta(hours=offset_hours)
    end = start + timedelta(minutes=30)
    slot = AppointmentSlot(
        responsable_user_id=responsable_id,
        starts_at=start,
        ends_at=end,
        location="Salle B12",
        is_available=available,
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return slot


def test_companion_appointment_intent_and_no_fabrication(sqlite_sessions):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        user = _create_user(db, "rdv-empty@example.com")
        res = CompanionAgentService.handle_turn(
            db,
            redis,
            user,
            CompanionChatRequest(message="Je voudrais prendre un rendez-vous"),
        )
        assert res.state == "appointment_selecting"
        assert res.available_slots == []
        assert "Aucun créneau" in res.reply


def test_companion_appointment_select_requires_explicit_confirmation(sqlite_sessions):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        resp = _create_user(db, "resp-1@example.com", role="responsable_nau")
        cand = _create_user(db, "cand-1@example.com", role="candidate")
        slot = _create_slot(db, resp.id, offset_hours=24)

        r1 = CompanionAgentService.handle_turn(
            db,
            redis,
            cand,
            CompanionChatRequest(message="Je veux un rdv"),
        )
        assert r1.state == "appointment_selecting"
        assert len(r1.available_slots) == 1
        assert r1.available_slots[0].id == slot.id

        r2 = CompanionAgentService.handle_turn(
            db,
            redis,
            cand,
            CompanionChatRequest(
                conversation_id=r1.conversation_id,
                selected_slot_id=slot.id,
                appointment_notes="Entretien admission",
            ),
        )
        assert r2.state == "appointment_awaiting_confirmation"
        assert r2.selected_slot is not None
        assert r2.selected_slot.id == slot.id
        assert r2.confirmation_token is not None
        assert db.query(Appointment).count() == 0
        resumed = CompanionAgentService.get_latest_resume(db, cand)
        assert resumed is not None
        assert resumed.conversation_id == r1.conversation_id
        assert resumed.state == "appointment_awaiting_confirmation"
        assert resumed.confirmation_token == r2.confirmation_token
        assert resumed.selected_slot is not None
        assert resumed.selected_slot.id == slot.id

        r3 = CompanionAgentService.handle_turn(
            db,
            redis,
            cand,
            CompanionChatRequest(
                conversation_id=r1.conversation_id,
                confirm=True,
                confirmation_token=r2.confirmation_token,
            ),
        )
        assert r3.state == "appointment_booked"
        assert r3.appointment_id is not None
        assert r3.appointment is not None
        assert r3.appointment.candidate_user_id == cand.id
        assert db.query(Appointment).count() == 1
        messages = (
            db.query(Message)
            .filter(Message.conversation_id == r1.conversation_id)
            .order_by(Message.id.asc())
            .all()
        )
        assert [message.role for message in messages] == [
            "user",
            "assistant",
            "assistant",
            "assistant",
        ]


def test_companion_appointment_slot_becomes_unavailable_returns_alternatives(sqlite_sessions):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        resp = _create_user(db, "resp-2@example.com", role="responsable_nau")
        cand1 = _create_user(db, "cand-2a@example.com", role="candidate")
        cand2 = _create_user(db, "cand-2b@example.com", role="candidate")
        slot1 = _create_slot(db, resp.id, offset_hours=24)
        slot2 = _create_slot(db, resp.id, offset_hours=48)

        r1 = CompanionAgentService.handle_turn(
            db,
            redis,
            cand1,
            CompanionChatRequest(
                selected_slot_id=slot1.id,
            ),
        )
        assert r1.state == "appointment_awaiting_confirmation"

        # cand2 réserve slot1 entre temps
        slot1.is_available = False
        db.commit()

        r2 = CompanionAgentService.handle_turn(
            db,
            redis,
            cand1,
            CompanionChatRequest(
                conversation_id=r1.conversation_id,
                confirm=True,
                confirmation_token=r1.confirmation_token,
            ),
        )
        assert r2.state == "appointment_unavailable"
        assert len(r2.available_slots) == 1
        assert r2.available_slots[0].id == slot2.id


def test_companion_appointment_isolation_between_candidates(sqlite_sessions):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        resp = _create_user(db, "resp-3@example.com", role="responsable_nau")
        cand1 = _create_user(db, "cand-3a@example.com", role="candidate")
        cand2 = _create_user(db, "cand-3b@example.com", role="candidate")
        slot = _create_slot(db, resp.id, offset_hours=24)

        r1 = CompanionAgentService.handle_turn(
            db,
            redis,
            cand1,
            CompanionChatRequest(selected_slot_id=slot.id),
        )
        with pytest.raises(SmartCampusException) as exc:
            CompanionAgentService.handle_turn(
                db,
                redis,
                cand2,
                CompanionChatRequest(
                    conversation_id=r1.conversation_id,
                    confirm=True,
                    confirmation_token=r1.confirmation_token,
                ),
            )
        assert exc.value.status_code == 404


def test_companion_appointment_missing_and_invalid_and_reused_token(sqlite_sessions):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        resp = _create_user(db, "resp-4@example.com", role="responsable_nau")
        cand = _create_user(db, "cand-4@example.com", role="candidate")
        slot = _create_slot(db, resp.id, offset_hours=24)

        r1 = CompanionAgentService.handle_turn(
            db, redis, cand, CompanionChatRequest(selected_slot_id=slot.id)
        )
        assert r1.state == "appointment_awaiting_confirmation"

        # Confirmation absente
        with pytest.raises(SmartCampusException) as exc_missing:
            CompanionAgentService.handle_turn(
                db,
                redis,
                cand,
                CompanionChatRequest(conversation_id=r1.conversation_id, confirm=True),
            )
        assert exc_missing.value.status_code == 409

        # Confirmation invalide
        with pytest.raises(SmartCampusException) as exc_invalid:
            CompanionAgentService.handle_turn(
                db,
                redis,
                cand,
                CompanionChatRequest(
                    conversation_id=r1.conversation_id,
                    confirm=True,
                    confirmation_token="invalid-token",
                ),
            )
        assert exc_invalid.value.status_code == 409

        # Confirmation valide
        r2 = CompanionAgentService.handle_turn(
            db,
            redis,
            cand,
            CompanionChatRequest(
                conversation_id=r1.conversation_id,
                confirm=True,
                confirmation_token=r1.confirmation_token,
            ),
        )
        assert r2.state == "appointment_booked"

        # Réutilisation du token après réservation
        with pytest.raises(SmartCampusException) as exc_reuse:
            CompanionAgentService.handle_turn(
                db,
                redis,
                cand,
                CompanionChatRequest(
                    conversation_id=r1.conversation_id,
                    confirm=True,
                    confirmation_token=r1.confirmation_token,
                ),
            )
        assert exc_reuse.value.status_code == 409


def test_companion_appointment_confirmation_invalidated_when_slot_changes(sqlite_sessions):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        resp = _create_user(db, "resp-stale@example.com", role="responsable_nau")
        cand = _create_user(db, "cand-stale@example.com", role="candidate")
        slot = _create_slot(db, resp.id, offset_hours=24)

        prepared = CompanionAgentService.handle_turn(
            db,
            redis,
            cand,
            CompanionChatRequest(selected_slot_id=slot.id),
        )
        slot.location = "Salle C21"
        db.commit()

        with pytest.raises(SmartCampusException) as exc:
            CompanionAgentService.handle_turn(
                db,
                redis,
                cand,
                CompanionChatRequest(
                    conversation_id=prepared.conversation_id,
                    confirm=True,
                    confirmation_token=prepared.confirmation_token,
                ),
            )
        assert exc.value.status_code == 409
        assert db.query(Appointment).count() == 0


def test_companion_appointment_token_from_other_conversation_and_cancel_isolation(sqlite_sessions):
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        resp = _create_user(db, "resp-5@example.com", role="responsable_nau")
        cand1 = _create_user(db, "cand-5a@example.com", role="candidate")
        cand2 = _create_user(db, "cand-5b@example.com", role="candidate")
        slot = _create_slot(db, resp.id, offset_hours=24)

        conv1 = CompanionAgentService.handle_turn(
            db, redis, cand1, CompanionChatRequest(selected_slot_id=slot.id)
        )
        conv2 = CompanionAgentService.handle_turn(
            db, redis, cand1, CompanionChatRequest(selected_slot_id=slot.id)
        )

        # Token de conv1 utilisé sur conv2 -> 409
        with pytest.raises(SmartCampusException) as exc_cross_conv:
            CompanionAgentService.handle_turn(
                db,
                redis,
                cand1,
                CompanionChatRequest(
                    conversation_id=conv2.conversation_id,
                    confirm=True,
                    confirmation_token=conv1.confirmation_token,
                ),
            )
        assert exc_cross_conv.value.status_code == 409

        # Annulation non autorisée par cand2 sur conv1 -> 404
        with pytest.raises(SmartCampusException) as exc_cancel:
            CompanionAgentService.handle_turn(
                db,
                redis,
                cand2,
                CompanionChatRequest(
                    conversation_id=conv1.conversation_id,
                    cancel_appointment=True,
                ),
            )
        assert exc_cancel.value.status_code == 404

        # Annulation autorisée par cand1 sur conv1
        r_cancel = CompanionAgentService.handle_turn(
            db,
            redis,
            cand1,
            CompanionChatRequest(
                conversation_id=conv1.conversation_id,
                cancel_appointment=True,
            ),
        )
        assert r_cancel.state == "appointment_cancelled"

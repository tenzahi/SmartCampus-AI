from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import SmartCampusException
from app.db.models import Appointment, AppointmentSlot, User
from app.schemas.appointment import AppointmentCreate
from app.services.appointment_service import AppointmentService
from epic23_test_support import alembic_head


def test_appointments_tables_and_alembic_head(test_postgres_engine):
    inspector = inspect(test_postgres_engine)
    with test_postgres_engine.connect() as connection:
        revision = connection.execute(
            text("SELECT version_num FROM public.alembic_version")
        ).scalar_one()
    assert revision == alembic_head()
    assert inspector.has_table(AppointmentSlot.__tablename__, schema="public")
    assert inspector.has_table(Appointment.__tablename__, schema="public")


def test_concurrent_booking_allows_only_one_winner_postgresql(test_postgres_engine):
    SessionLocal = sessionmaker(
        bind=test_postgres_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    created_user_ids: list[int] = []
    slot_id: int | None = None
    test_run_id = uuid4().hex
    try:
        with SessionLocal() as db:
            for suffix, full_name, role in (
                ("resp", "Resp", "responsable_nau"),
                ("cand1", "Cand1", "candidate"),
                ("cand2", "Cand2", "candidate"),
            ):
                user_id = db.execute(
                    text(
                        """
                        INSERT INTO public.users (email, password_hash, full_name, role, is_active)
                        VALUES (:email, 'h', :full_name, :role, true)
                        RETURNING id
                        """
                    ),
                    {
                        "email": f"pg-{suffix}-{test_run_id}@example.com",
                        "full_name": full_name,
                        "role": role,
                    },
                ).scalar_one()
                created_user_ids.append(user_id)

            resp_id, cand1_id, cand2_id = created_user_ids
            start = datetime.now(timezone.utc) + timedelta(days=3)
            slot_id = db.execute(
                text(
                    """
                    INSERT INTO public.appointment_slots (responsable_user_id, starts_at, ends_at, is_available)
                    VALUES (:rid, :s, :e, true)
                    RETURNING id
                    """
                ),
                {"rid": resp_id, "s": start, "e": start + timedelta(minutes=30)},
            ).scalar_one()
            db.commit()

        def _try_book(uid: int) -> str:
            with SessionLocal() as db:
                try:
                    AppointmentService.book_slot(db, uid, AppointmentCreate(slot_id=slot_id))
                    return "ok"
                except SmartCampusException as exc:
                    return f"err:{exc.status_code}"

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(_try_book, [cand1_id, cand2_id]))

        assert sorted(results) == ["err:409", "ok"]
    finally:
        with SessionLocal() as db:
            if slot_id is not None:
                db.query(Appointment).filter(Appointment.slot_id == slot_id).delete(
                    synchronize_session=False
                )
                db.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id).delete(
                    synchronize_session=False
                )
            if created_user_ids:
                db.query(User).filter(User.id.in_(created_user_ids)).delete(
                    synchronize_session=False
                )
            db.commit()

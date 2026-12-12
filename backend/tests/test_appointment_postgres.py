from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import SmartCampusException
from app.db.models import Appointment, AppointmentSlot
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
    with SessionLocal() as db:
        resp_id = db.execute(
            text(
                """
                INSERT INTO public.users (email, password_hash, full_name, role, is_active)
                VALUES ('pg-resp@example.com', 'h', 'Resp', 'responsable_nau', true)
                ON CONFLICT (email) DO UPDATE SET role = 'responsable_nau'
                RETURNING id
                """
            )
        ).scalar_one()
        cand1_id = db.execute(
            text(
                """
                INSERT INTO public.users (email, password_hash, full_name, role, is_active)
                VALUES ('pg-cand1@example.com', 'h', 'Cand1', 'candidate', true)
                ON CONFLICT (email) DO UPDATE SET role = 'candidate'
                RETURNING id
                """
            )
        ).scalar_one()
        cand2_id = db.execute(
            text(
                """
                INSERT INTO public.users (email, password_hash, full_name, role, is_active)
                VALUES ('pg-cand2@example.com', 'h', 'Cand2', 'candidate', true)
                ON CONFLICT (email) DO UPDATE SET role = 'candidate'
                RETURNING id
                """
            )
        ).scalar_one()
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

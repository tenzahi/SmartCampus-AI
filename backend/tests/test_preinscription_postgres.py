import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.db.models import Preinscription
from epic23_test_support import alembic_head


@pytest.fixture
def pg_connection(test_postgres_engine):
    with test_postgres_engine.connect() as connection:
        connection = connection.execution_options(
            schema_translate_map={None: "public"}
        )
        transaction = connection.begin()
        try:
            yield connection
        finally:
            if transaction.is_active:
                transaction.rollback()


def test_preinscriptions_table_exists_and_alembic_head(test_postgres_engine):
    inspector = inspect(test_postgres_engine)
    with test_postgres_engine.connect() as connection:
        revision = connection.execute(
            text("SELECT version_num FROM public.alembic_version")
        ).scalar_one()
    assert revision == alembic_head()
    assert inspector.has_table(Preinscription.__tablename__, schema="public")


def test_preinscriptions_status_check_constraint_postgresql(pg_connection):
    user_id = pg_connection.execute(
        text(
            """
            INSERT INTO public.users (email, password_hash, full_name, role, is_active)
            VALUES ('pg-pre@example.com', 'hash', 'PG Pre', 'candidate', true)
            RETURNING id
            """
        )
    ).scalar_one()

    with pytest.raises(IntegrityError):
        pg_connection.execute(
            text(
                """
                INSERT INTO public.preinscriptions (user_id, programme_id, academic_year, status)
                VALUES (:uid, 1, '2026-2027', 'invalid_status')
                """
            ),
            {"uid": user_id},
        )

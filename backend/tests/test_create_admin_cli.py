from __future__ import annotations

from contextlib import contextmanager
from threading import Event, Thread

import pytest
from sqlalchemy import create_engine, text

from app.cli.create_admin import (
    BootstrapError,
    bootstrap_admin,
    validate_database_target,
)
from app.core.security import verify_password
from app.db.models import User
from epic23_test_support import jwt_headers, login_candidate, register_candidate, set_user_role


class FakeSession:
    def __init__(self, existing_admin_id: int | None = None):
        self.existing_admin_id = existing_admin_id
        self.added: list[User] = []
        self.executed: list[tuple[object, dict[str, int]]] = []

    def execute(self, statement, parameters):
        self.executed.append((statement, parameters))

    def scalar(self, _statement):
        return self.existing_admin_id

    def add(self, user: User):
        self.added.append(user)

    def flush(self):
        return None


class FakeSessionFactory:
    def __init__(self, session: FakeSession):
        self.session = session

    @contextmanager
    def begin(self):
        yield self.session


def _production_engine():
    return create_engine("postgresql+psycopg://cli-host:5432/smartcampus")


def _inputs(*values: str):
    iterator = iter(values)
    return lambda _prompt: next(iterator)


def test_bootstrap_creates_only_active_admin_and_hashes_password(capsys):
    session = FakeSession()

    bootstrap_admin(
        database_engine=_production_engine(),
        session_factory=FakeSessionFactory(session),
        input_fn=_inputs("oui", "Ada Lovelace", "ada@example.com"),
        password_fn=_inputs("StrongPassword123!", "StrongPassword123!"),
    )

    created = session.added[0]
    assert created.role == "admin"
    assert created.is_active is True
    assert created.email == "ada@example.com"
    assert created.password_hash != "StrongPassword123!"
    assert verify_password("StrongPassword123!", created.password_hash)
    assert "StrongPassword123!" not in capsys.readouterr().out
    assert "pg_advisory_xact_lock" in str(session.executed[0][0])


def test_bootstrap_refuses_when_an_admin_already_exists():
    session = FakeSession(existing_admin_id=1)

    with pytest.raises(BootstrapError, match="existe déjà"):
        bootstrap_admin(
            database_engine=_production_engine(),
            session_factory=FakeSessionFactory(session),
            input_fn=_inputs("oui", "Ada Lovelace", "ada@example.com"),
            password_fn=_inputs("StrongPassword123!", "StrongPassword123!"),
        )

    assert session.added == []


@pytest.mark.parametrize(
    "url, message",
    [
        ("postgresql+psycopg://cli-host:5432/smartcampus_test", "smartcampus_test"),
        ("postgresql+psycopg://cli-host:5435/smartcampus", "5435"),
        ("sqlite:///smartcampus.db", "PostgreSQL"),
    ],
)
def test_bootstrap_refuses_unsafe_database_targets(url, message):
    with pytest.raises(BootstrapError, match=message):
        validate_database_target(create_engine(url))


def test_postgresql_advisory_lock_serializes_concurrent_bootstrap_attempts(
    test_postgres_engine,
):
    first = test_postgres_engine.connect()
    first_transaction = first.begin()
    second_acquired = Event()
    release_second = Event()

    first.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": 839_241_607_114},
    )

    def acquire_second_lock():
        with test_postgres_engine.connect() as second:
            with second.begin():
                second.execute(
                    text("SELECT pg_advisory_xact_lock(:lock_key)"),
                    {"lock_key": 839_241_607_114},
                )
                second_acquired.set()
                release_second.wait(timeout=5)

    worker = Thread(target=acquire_second_lock)
    worker.start()
    assert not second_acquired.wait(timeout=0.25)

    first_transaction.commit()
    first.close()
    assert second_acquired.wait(timeout=5)
    release_second.set()
    worker.join(timeout=5)
    assert not worker.is_alive()


def test_candidate_cannot_change_own_role(epic23_app, fake_redis, sqlite_sessions):
    client = epic23_app(fake_redis)
    registration = register_candidate(client, "admin-self-role@example.com")
    set_user_role(sqlite_sessions, registration["user_id"], "admin")
    token = login_candidate(client, "admin-self-role@example.com")["access_token"]

    response = client.patch(
        f"/api/admin/users/{registration['user_id']}/role",
        headers=jwt_headers(token),
        json={"role": "candidate"},
    )

    assert response.status_code == 403


def test_public_registration_stays_candidate(epic23_app, fake_redis):
    client = epic23_app(fake_redis)
    response = client.post(
        "/api/auth/register",
        json={
            "email": "public-candidate@example.com",
            "password": "StrongPassword123!",
            "full_name": "Public Candidate",
            "role": "admin",
        },
    )

    assert response.status_code == 201
    token = client.post(
        "/api/auth/login",
        data={
            "username": "public-candidate@example.com",
            "password": "StrongPassword123!",
        },
    ).json()["access_token"]
    profile = client.get("/api/auth/me", headers=jwt_headers(token))
    assert profile.json()["role"] == "candidate"

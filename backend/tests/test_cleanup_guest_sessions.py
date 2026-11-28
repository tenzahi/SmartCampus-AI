from types import SimpleNamespace

import pytest

from app.tasks import cleanup_guest_sessions


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar(self):
        return self.value


class FakeDatabase:
    bind = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))

    def __init__(self, database_name):
        self.database_name = database_name

    def scalar(self, _statement):
        return self.database_name

    def execute(self, statement, _parameters=None):
        if "pg_try_advisory_lock" in str(statement):
            return FakeResult(True)
        return FakeResult(True)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


@pytest.mark.parametrize(
    ("expected_database", "connected_database", "message"),
    [
        (None, "smartcampus_test", "n'est pas configuré"),
        ("smartcampus", "smartcampus_test", "ne correspond pas"),
    ],
)
def test_cleanup_refuses_unverified_database(
    monkeypatch,
    expected_database,
    connected_database,
    message,
):
    if expected_database is None:
        monkeypatch.delenv("GUEST_SESSION_CLEANUP_EXPECTED_DATABASE", raising=False)
    else:
        monkeypatch.setenv(
            "GUEST_SESSION_CLEANUP_EXPECTED_DATABASE",
            expected_database,
        )

    monkeypatch.setattr(
        cleanup_guest_sessions,
        "SessionLocal",
        lambda: FakeDatabase(connected_database),
    )
    cleanup_calls = []
    monkeypatch.setattr(
        cleanup_guest_sessions,
        "cleanup_expired_guest_sessions",
        lambda *_args, **_kwargs: cleanup_calls.append(True),
    )

    with pytest.raises(RuntimeError, match=message):
        cleanup_guest_sessions.run_cleanup_once()

    assert cleanup_calls == []


def test_cleanup_runs_only_for_explicitly_verified_database(monkeypatch):
    monkeypatch.setenv(
        "GUEST_SESSION_CLEANUP_EXPECTED_DATABASE",
        "smartcampus_test",
    )
    monkeypatch.setattr(
        cleanup_guest_sessions,
        "SessionLocal",
        lambda: FakeDatabase("smartcampus_test"),
    )
    cleanup_calls = []

    def cleanup_batch(_db, *, batch_size):
        cleanup_calls.append(batch_size)
        return 0

    monkeypatch.setattr(
        cleanup_guest_sessions,
        "cleanup_expired_guest_sessions",
        cleanup_batch,
    )

    assert cleanup_guest_sessions.run_cleanup_once(batch_size=17) == 0
    assert cleanup_calls == [17]

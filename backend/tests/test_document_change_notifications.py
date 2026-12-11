"""Tests unitaires des notifications de changement SA-47."""

from __future__ import annotations

import logging

import pytest

from app.services.document_indexing import (
    ChangeEvent,
    ChangeEventKind,
    DocumentChangeNotifier,
    notify_document_created,
    notify_document_deleted,
    notify_document_modified,
)


class RecordingSink:
    def __init__(self) -> None:
        self.events: list[ChangeEvent] = []

    def publish(self, event: ChangeEvent) -> None:
        self.events.append(event)


class FailingSink:
    def __init__(self) -> None:
        self.calls = 0

    def publish(self, event: ChangeEvent) -> None:
        self.calls += 1
        raise RuntimeError("sink indisponible")


def test_document_created_publishes_event() -> None:
    sink = RecordingSink()
    notifier = DocumentChangeNotifier(sink)

    assert notifier.document_created(42, "source-v1") is True
    assert len(sink.events) == 1
    event = sink.events[0]
    assert event.document_id == 42
    assert event.kind is ChangeEventKind.CREATED
    assert event.source_fingerprint == "source-v1"


def test_document_modified_publishes_event() -> None:
    sink = RecordingSink()

    assert (
        DocumentChangeNotifier(sink).document_modified(42, "source-v2")
        is True
    )

    assert sink.events[0].kind is ChangeEventKind.MODIFIED
    assert sink.events[0].source_fingerprint == "source-v2"


def test_document_deleted_publishes_event_without_fingerprint() -> None:
    sink = RecordingSink()
    notifier = DocumentChangeNotifier(sink)

    assert notifier.notify(ChangeEventKind.DELETED, 42, "source-v1") is True

    event = sink.events[0]
    assert event.kind is ChangeEventKind.DELETED
    assert event.source_fingerprint is None


def test_blank_fingerprint_is_normalized() -> None:
    sink = RecordingSink()

    DocumentChangeNotifier(sink).document_created(42, "   ")

    assert sink.events[0].source_fingerprint is None


def test_string_kind_is_accepted() -> None:
    sink = RecordingSink()

    assert DocumentChangeNotifier(sink).notify("modified", 42) is True
    assert sink.events[0].kind is ChangeEventKind.MODIFIED


def test_invalid_kind_is_rejected_before_publish() -> None:
    sink = RecordingSink()

    with pytest.raises(ValueError):
        DocumentChangeNotifier(sink).notify("renamed", 42)

    assert sink.events == []


def test_invalid_document_id_is_rejected() -> None:
    sink = RecordingSink()

    with pytest.raises(ValueError):
        DocumentChangeNotifier(sink).document_created(0)


def test_sink_failure_is_best_effort_and_logged(caplog) -> None:
    sink = FailingSink()
    notifier = DocumentChangeNotifier(sink)

    with caplog.at_level(
        logging.ERROR,
        logger="app.services.document_indexing.notifications",
    ):
        published = notifier.document_modified(42, "source-v2")

    assert published is False
    assert sink.calls == 1
    assert "Échec de publication" in caplog.text
    assert "document_id=42" in caplog.text


def test_strict_mode_reraises_sink_failure() -> None:
    notifier = DocumentChangeNotifier(FailingSink(), strict=True)

    with pytest.raises(RuntimeError, match="sink indisponible"):
        notifier.document_created(42)


def test_function_helpers_publish_events() -> None:
    sink = RecordingSink()

    assert notify_document_created(sink, 1, "v1") is True
    assert notify_document_modified(sink, 2, "v2") is True
    assert notify_document_deleted(sink, 3) is True

    assert [event.kind for event in sink.events] == [
        ChangeEventKind.CREATED,
        ChangeEventKind.MODIFIED,
        ChangeEventKind.DELETED,
    ]
    assert [event.document_id for event in sink.events] == [1, 2, 3]

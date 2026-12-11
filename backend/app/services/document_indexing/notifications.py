"""Notifications de changement destinées à SA-42 et SA-44 à SA-46.

SA-42 (création/suppression) et SA-44 à SA-46 (modification/indexation)
doivent appeler ces fonctions **après le commit** de leur transaction.

Par défaut, une panne du sink ne casse pas l'opération métier : elle est
journalisée et la fonction retourne ``False``. Le mode ``strict`` permet
aux tests et aux outils de diagnostic de faire remonter l'erreur.
"""

from __future__ import annotations

import logging
from typing import Protocol

from .contracts import (
    ChangeEvent,
    ChangeEventKind,
    ChangeEventSink,
    normalize_fingerprint,
)

logger = logging.getLogger(__name__)


class _SupportsPublish(Protocol):
    def publish(self, event: ChangeEvent) -> None: ...


class DocumentChangeNotifier:
    """Émet des événements de création, modification et suppression."""

    def __init__(
        self,
        sink: ChangeEventSink | _SupportsPublish,
        *,
        strict: bool = False,
        logger_: logging.Logger | None = None,
    ) -> None:
        self._sink = sink
        self._strict = strict
        self._logger = logger_ or logger

    def document_created(
        self,
        document_id: int,
        source_fingerprint: str | None = None,
    ) -> bool:
        """Signale la création d'un document après commit."""

        return self.notify(
            ChangeEventKind.CREATED,
            document_id,
            source_fingerprint,
        )

    def document_modified(
        self,
        document_id: int,
        source_fingerprint: str | None = None,
    ) -> bool:
        """Signale la modification d'un document après commit."""

        return self.notify(
            ChangeEventKind.MODIFIED,
            document_id,
            source_fingerprint,
        )

    def document_deleted(self, document_id: int) -> bool:
        """Signale la suppression d'un document après commit."""

        return self.notify(ChangeEventKind.DELETED, document_id)

    def notify(
        self,
        kind: ChangeEventKind | str,
        document_id: int,
        source_fingerprint: str | None = None,
    ) -> bool:
        """Publie un événement et retourne ``True`` en cas de succès."""

        event_kind = ChangeEventKind(kind)
        fingerprint = normalize_fingerprint(source_fingerprint)
        if event_kind is ChangeEventKind.DELETED:
            fingerprint = None

        event = ChangeEvent(
            document_id=document_id,
            kind=event_kind,
            source_fingerprint=fingerprint,
        )

        try:
            self._sink.publish(event)
        except Exception:  # noqa: BLE001 - la notification est best-effort
            if self._strict:
                raise
            self._logger.exception(
                "Échec de publication d'un événement d'indexation "
                "(document_id=%s, kind=%s).",
                document_id,
                event_kind.value,
            )
            return False
        return True


def notify_document_created(
    sink: ChangeEventSink | _SupportsPublish,
    document_id: int,
    source_fingerprint: str | None = None,
) -> bool:
    """Raccourci fonctionnel pour SA-42 après une création."""

    return DocumentChangeNotifier(sink).document_created(
        document_id,
        source_fingerprint,
    )


def notify_document_modified(
    sink: ChangeEventSink | _SupportsPublish,
    document_id: int,
    source_fingerprint: str | None = None,
) -> bool:
    """Raccourci fonctionnel pour SA-44 à SA-46 après une modification."""

    return DocumentChangeNotifier(sink).document_modified(
        document_id,
        source_fingerprint,
    )


def notify_document_deleted(
    sink: ChangeEventSink | _SupportsPublish,
    document_id: int,
) -> bool:
    """Raccourci fonctionnel pour SA-42 après une suppression."""

    return DocumentChangeNotifier(sink).document_deleted(document_id)

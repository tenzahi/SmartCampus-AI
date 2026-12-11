"""Adaptateurs generiques et utilitaires de test pour SA-47.

Ce module ne contient aucun adaptateur PostgreSQL/Redis/Ollama ni aucune
connaissance du schema Rim. Les classes ici servent soit de pont generique
(FunctionDocumentIndexer), soit de support de test local (InMemoryDocumentLock).
"""

from __future__ import annotations

import threading
from collections.abc import Callable


class FunctionDocumentIndexer:
    """Adapte une fonction Python simple au port ``DocumentIndexer``.

    Le contrat ``DocumentIndexer`` attend une methode ``index_document``. Les
    implementations Rim peuvent fournir une fonction Python ; cet adaptateur les
    branche sans modifier le protocole.
    """

    def __init__(self, function: Callable[[int], None]) -> None:
        self._function = function

    def index_document(self, document_id: int) -> None:
        self._function(document_id)


class InMemoryDocumentLock:
    """Verrou en memoire par document, reserve aux tests/developpement.

    Cette implementation est volontairement simple et non distribuee. Elle ne
    remplace pas un verrou durable (ex. PostgreSQL) pour l'execution reelle.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._held: set[int] = set()

    def acquire(self, document_id: int) -> bool:
        with self._lock:
            if document_id in self._held:
                return False
            self._held.add(document_id)
            return True

    def release(self, document_id: int) -> None:
        with self._lock:
            self._held.discard(document_id)

    def is_held(self, document_id: int) -> bool:
        with self._lock:
            return document_id in self._held

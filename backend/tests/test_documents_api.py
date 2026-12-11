"""Tests de l'API documentaire (SA-41 / SA-42).

Ces tests n'utilisent ni PostgreSQL ni Ollama : le stockage, le service
et le pipeline d'indexation sont remplacés par des doubles.
"""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import documents as documents_routes
from app.core.dependencies import catalogue_writer
from app.core.exceptions import SmartCampusException, smartcampus_exception_handler
from app.db.session import get_db
from app.services.document_pipeline import DocumentPipelineError
from app.services.document_storage import DocumentStorageError


class FakeSession:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def refresh(self, obj):
        pass

    def close(self):
        pass


def make_document(document_id=1, **overrides):
    now = datetime.now(timezone.utc)
    data = dict(
        id=document_id,
        filename="abc.txt",
        original_filename="brochure.txt",
        file_path="/storage/abc.txt",
        content_type="text/plain",
        file_size=12,
        programme_id=13,
        programme_pedagogique_id=None,
        current_version=1,
        indexed_version=None,
        status="uploaded",
        indexing_error=None,
        uploaded_by=1,
        created_at=now,
        updated_at=now,
    )
    data.update(overrides)
    return SimpleNamespace(**data)


@pytest.fixture
def env(monkeypatch):
    state = SimpleNamespace(
        db=FakeSession(),
        documents={},
        deleted_files=[],
        indexed=[],
        pipeline_error=None,
        storage_error=None,
    )

    def fake_save(file):
        if state.storage_error:
            raise DocumentStorageError(state.storage_error)
        return f"/storage/{file.filename}", 42

    def fake_delete(path):
        state.deleted_files.append(path)
        return True

    def fake_process(db, document):
        state.indexed.append((document.id, document.current_version))
        if state.pipeline_error:
            document.status = "failed"
            document.indexing_error = state.pipeline_error
            raise DocumentPipelineError(state.pipeline_error)
        document.status = "indexed"
        document.indexed_version = document.current_version
        return 1

    def fake_create(db, **kwargs):
        document_id = len(state.documents) + 1
        document = make_document(
            document_id,
            filename=kwargs["filename"],
            original_filename=kwargs["original_filename"],
            file_path=kwargs["file_path"],
            file_size=kwargs["file_size"],
            programme_id=kwargs["programme_id"],
            uploaded_by=kwargs["uploaded_by"],
        )
        state.documents[document_id] = document
        return document

    service = documents_routes.DocumentService
    monkeypatch.setattr(documents_routes, "save_document", fake_save)
    monkeypatch.setattr(documents_routes, "delete_document", fake_delete)
    monkeypatch.setattr(
        documents_routes.DocumentPipeline, "process_document", staticmethod(fake_process)
    )
    monkeypatch.setattr(service, "create_document", staticmethod(fake_create))
    monkeypatch.setattr(
        service,
        "get_document_by_id",
        staticmethod(lambda db, document_id: state.documents.get(document_id)),
    )
    monkeypatch.setattr(
        service,
        "list_documents",
        staticmethod(lambda db, skip, limit: list(state.documents.values())[skip:skip + limit]),
    )
    monkeypatch.setattr(
        service,
        "delete_document",
        staticmethod(lambda db, document: state.documents.pop(document.id)),
    )

    app = FastAPI()
    app.add_exception_handler(SmartCampusException, smartcampus_exception_handler)
    app.include_router(documents_routes.router)
    app.dependency_overrides[get_db] = lambda: state.db
    app.dependency_overrides[catalogue_writer] = lambda: SimpleNamespace(id=1, role="admin")

    state.client = TestClient(app)
    return state


def upload(client, filename="brochure.txt", etablissement="IIT"):
    return client.post(
        "/api/documents/upload",
        files={"file": (filename, b"Contenu de test", "text/plain")},
        data={"etablissement": etablissement, "programme_id": "13"},
    )


def test_upload_indexes_document(env):
    response = upload(env.client)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "indexed"
    assert body["current_version"] == 1
    assert body["indexed_version"] == 1
    assert env.indexed == [(1, 1)]


def test_upload_invalid_file_returns_400_not_500(env):
    env.storage_error = "Format non autorisé. Formats acceptés : PDF, DOCX et TXT."

    response = upload(env.client, filename="virus.exe")

    assert response.status_code == 400
    assert "Format non autorisé" in response.json()["error"]
    assert env.documents == {}


def test_upload_invalid_etablissement_returns_400(env):
    response = upload(env.client, etablissement="XYZ")

    assert response.status_code == 400
    assert env.documents == {}


def test_upload_keeps_document_when_indexing_fails(env):
    env.pipeline_error = "Ollama indisponible"

    response = upload(env.client)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "failed"
    assert body["indexing_error"] == "Ollama indisponible"
    assert body["indexed_version"] is None


def test_new_version_increments_and_reindexes(env):
    upload(env.client)

    response = env.client.post(
        "/api/documents/1/versions",
        files={"file": ("brochure_v2.txt", b"Nouveau contenu", "text/plain")},
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["current_version"] == 2
    assert body["indexed_version"] == 2
    assert body["original_filename"] == "brochure_v2.txt"
    assert env.indexed == [(1, 1), (1, 2)]
    # L'ancien fichier est supprimé du stockage.
    assert env.deleted_files == ["/storage/brochure.txt"]


def test_new_version_failure_keeps_previous_indexed_version(env):
    upload(env.client)
    env.pipeline_error = "Aucun texte exploitable"

    response = env.client.post(
        "/api/documents/1/versions",
        files={"file": ("vide.txt", b" ", "text/plain")},
    )

    body = response.json()
    assert body["current_version"] == 2
    assert body["indexed_version"] == 1
    assert body["status"] == "failed"


def test_new_version_unknown_document_returns_404(env):
    response = env.client.post(
        "/api/documents/99/versions",
        files={"file": ("x.txt", b"x", "text/plain")},
    )

    assert response.status_code == 404


def test_new_version_invalid_file_returns_400(env):
    upload(env.client)
    env.storage_error = "Le contenu du fichier n'est pas un PDF valide."

    response = env.client.post(
        "/api/documents/1/versions",
        files={"file": ("faux.pdf", b"pas un pdf", "application/pdf")},
    )

    assert response.status_code == 400
    assert env.documents[1].current_version == 1


def test_list_detail_and_delete(env):
    upload(env.client)
    upload(env.client, filename="autre.txt")

    listing = env.client.get("/api/documents/")
    assert listing.status_code == 200
    assert [d["id"] for d in listing.json()] == [1, 2]

    assert env.client.get("/api/documents/?limit=0").status_code == 400

    detail = env.client.get("/api/documents/2")
    assert detail.status_code == 200
    assert detail.json()["original_filename"] == "autre.txt"

    assert env.client.delete("/api/documents/2").status_code == 204
    assert env.client.get("/api/documents/2").status_code == 404
    assert env.client.delete("/api/documents/2").status_code == 404
    assert "/storage/autre.txt" in env.deleted_files


def test_document_model_can_be_flushed_without_catalogue_models():
    """Régression de l'erreur 500 à l'upload (NoReferencedTableError).

    Les tables du catalogue ne sont pas des modèles ORM : le modèle Document
    ne doit pas y déclarer de ForeignKey, sinon le tri des tables au flush
    échoue.
    """
    from sqlalchemy.orm import configure_mappers

    from app.db.models import Document

    configure_mappers()
    # Déclenche le calcul utilisé par Session.flush().
    assert Document.__mapper__.base_mapper._sorted_tables

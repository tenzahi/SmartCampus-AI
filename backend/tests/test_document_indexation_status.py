"""SA-94 : suivi des mises à jour de la base vectorielle."""

from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import documents as documents_routes
from app.core.dependencies import catalogue_writer
from app.db.models import Document, DocumentChunk
from app.db.session import get_db
from app.services.document_service import DocumentService


def add_document(db, status, current, indexed, chunks=()):
    document = Document(
        filename="f.txt",
        original_filename="f.txt",
        file_path="/tmp/f.txt",
        content_type="text/plain",
        file_size=10,
        programme_id=1,
        current_version=current,
        indexed_version=indexed,
        status=status,
    )
    db.add(document)
    db.flush()
    for index, version in enumerate(chunks):
        db.add(
            DocumentChunk(
                document_id=document.id,
                document_version=version,
                etablissement="IIT",
                titre_document="f.txt",
                chunk_index=index,
                contenu="texte",
                embedding=[0.0] * 1024,
            )
        )
    db.commit()
    return document.id


def test_base_vide(sqlite_sessions):
    with sqlite_sessions() as db:
        suivi = DocumentService.get_indexation_status(db)
    assert suivi["total_documents"] == 0
    assert suivi["derniere_indexation"] is None


def test_suivi_compte_les_etats_et_les_chunks_de_la_version_active(sqlite_sessions):
    with sqlite_sessions() as db:
        # Deux chunks actifs (v2) et un chunk historique (v1), non compté.
        a_jour = add_document(db, "indexed", 2, 2, chunks=(1, 2, 2))
        # Échec de la v2 : la v1 reste utilisée par la recherche.
        en_echec = add_document(db, "failed", 2, 1, chunks=(1,))
        en_attente = add_document(db, "uploaded", 1, None)

        application = FastAPI()
        application.include_router(documents_routes.router)
        application.dependency_overrides[get_db] = lambda: db
        application.dependency_overrides[catalogue_writer] = lambda: SimpleNamespace(id=1)
        response = TestClient(application).get("/api/documents/indexation")

    assert response.status_code == 200, response.text
    suivi = response.json()
    assert suivi["total_documents"] == 3
    assert (suivi["a_jour"], suivi["en_echec"], suivi["en_attente"]) == (1, 1, 1)
    assert suivi["chunks_actifs"] == 3
    assert suivi["derniere_indexation"] is not None
    assert {d["document_id"]: d["chunks_actifs"] for d in suivi["documents"]} == {
        a_jour: 2,
        en_echec: 1,
        en_attente: 0,
    }

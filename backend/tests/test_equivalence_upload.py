import hashlib
import io
import zipfile
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import EquivalenceDocument
from app.services import private_document_storage
from app.services.equivalence_extraction_service import (
    EquivalenceExtractionService,
)
from app.services.private_document_storage import PrivateDocumentStorage
from epic23_test_support import (
    jwt_headers,
    login_candidate,
    register_candidate,
    set_user_role,
)


REQUEST_PAYLOAD = {
    "origin_institution": "Université Exemple",
    "origin_country": "Tunisie",
    "origin_degree": "Licence en informatique",
    "origin_level": "Licence",
    "graduation_year": 2024,
}
DOCX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument."
    "wordprocessingml.document.main+xml"
)


@pytest.fixture
def upload_root(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "equivalence_storage_dir", tmp_path)
    return tmp_path


def _valid_docx(extra_entries=None, document_xml=None):
    archive_buffer = io.BytesIO()
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Override PartName="/word/document.xml" '
        f'ContentType="{DOCX_CONTENT_TYPE}"/>'
        "</Types>"
    )
    document = document_xml or (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main"><w:body/></w:document>'
    )
    with zipfile.ZipFile(archive_buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("word/document.xml", document)
        for name, contents in extra_entries or []:
            archive.writestr(name, contents)
    return archive_buffer.getvalue()


def _prepare_request(client, email="candidate-upload@example.com"):
    register_candidate(client, email)
    token = login_candidate(client, email)["access_token"]
    response = client.post(
        "/api/equivalences",
        headers=jwt_headers(token),
        json=REQUEST_PAYLOAD,
    )
    assert response.status_code == 201, response.text
    return token, response.json()["id"]


def _upload(
    client,
    token,
    request_id,
    *,
    document_type="transcript",
    filename="document.pdf",
    content=b"%PDF-1.7\nvalid pdf body\n%%EOF\n",
    content_type="application/pdf",
):
    return client.post(
        f"/api/equivalences/{request_id}/documents",
        headers=jwt_headers(token),
        data={"document_type": document_type},
        files={"file": (filename, content, content_type)},
    )


@pytest.mark.parametrize(
    ("document_type", "filename", "content", "declared_type", "expected_type"),
    [
        (
            "transcript",
            "notes.pdf",
            b"%PDF-1.7\nvalid pdf body\n%%EOF\n",
            "application/msword",
            "application/pdf",
        ),
        (
            "course_description",
            "descriptif.docx",
            _valid_docx(),
            "application/octet-stream",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        (
            "course_description",
            "descriptif.pdf",
            b"%PDF-1.7\nvalid pdf body\n%%EOF\n",
            "application/pdf",
            "application/pdf",
        ),
        (
            "transcript",
            "notes.docx",
            _valid_docx(),
            "application/octet-stream",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
    ],
)
def test_upload_pdf_et_docx_pour_les_deux_types_document(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    upload_root,
    monkeypatch,
    document_type,
    filename,
    content,
    declared_type,
    expected_type,
):
    monkeypatch.setattr(
        EquivalenceExtractionService,
        "extract_document",
        staticmethod(lambda content, mime_type: SimpleNamespace(blocks=())),
    )
    client = epic23_app(fake_redis)
    token, request_id = _prepare_request(client)

    response = _upload(
        client,
        token,
        request_id,
        document_type=document_type,
        filename=filename,
        content=content,
        content_type=declared_type,
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["request_id"] == request_id
    assert body["document_type"] == document_type
    assert body["original_filename"] == filename
    assert body["size_bytes"] == len(content)
    assert body["mime_type"] == expected_type
    assert body["sha256"] == hashlib.sha256(content).hexdigest()
    assert body["status"] == "extracted"
    assert "storage_key" not in body
    assert str(upload_root) not in response.text
    assert "path" not in body

    with sqlite_sessions() as db:
        document = db.get(EquivalenceDocument, body["id"])
        assert document is not None
        assert document.storage_key != filename
        assert (upload_root / document.storage_key).is_file()
        assert document.sha256 == body["sha256"]
        assert document.mime_type == expected_type


def test_nom_original_ne_devient_pas_un_chemin_de_stockage(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    upload_root,
):
    client = epic23_app(fake_redis)
    token, request_id = _prepare_request(client)

    response = _upload(
        client,
        token,
        request_id,
        filename=r"..\..\notes.pdf",
    )

    assert response.status_code == 201, response.text
    assert response.json()["original_filename"] == "notes.pdf"
    assert "storage_key" not in response.json()
    with sqlite_sessions() as db:
        document = db.get(EquivalenceDocument, response.json()["id"])
        assert document is not None
        assert document.storage_key != r"..\..\notes.pdf"
        assert list(upload_root.iterdir()) == [
            upload_root / document.storage_key
        ]


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("not-supported.txt", b"%PDF-1.7\nvalid pdf body\n%%EOF\n"),
        ("not-a-pdf.pdf", b"%PDF-1.7\ntruncated document"),
        ("not-a-docx.docx", b"not a zip archive"),
        ("mismatched.docx", b"%PDF-1.7\nvalid pdf body\n%%EOF\n"),
        ("mismatched.pdf", _valid_docx()),
    ],
)
def test_upload_refuse_fichier_corrompu_ou_extension_incompatible(
    epic23_app,
    fake_redis,
    upload_root,
    filename,
    content,
):
    client = epic23_app(fake_redis)
    token, request_id = _prepare_request(client)

    response = _upload(
        client,
        token,
        request_id,
        filename=filename,
        content=content,
    )

    assert response.status_code == 415
    assert list(upload_root.iterdir()) == []


def test_upload_refuse_fichier_vide(epic23_app, fake_redis, upload_root):
    client = epic23_app(fake_redis)
    token, request_id = _prepare_request(client)

    response = _upload(
        client,
        token,
        request_id,
        filename="vide.pdf",
        content=b"",
    )

    assert response.status_code == 400
    assert list(upload_root.iterdir()) == []


def test_upload_refuse_depassement_de_taille(
    epic23_app,
    fake_redis,
    upload_root,
    monkeypatch,
):
    monkeypatch.setattr(settings, "equivalence_upload_max_bytes", 32)
    client = epic23_app(fake_redis)
    token, request_id = _prepare_request(client)

    response = _upload(
        client,
        token,
        request_id,
        content=b"%PDF-1.7\n" + b"x" * 64 + b"\n%%EOF\n",
    )

    assert response.status_code == 413
    assert list(upload_root.iterdir()) == []


def test_upload_refuse_docx_avec_trop_dentrees(
    epic23_app,
    fake_redis,
    upload_root,
    monkeypatch,
):
    monkeypatch.setattr(private_document_storage, "MAX_DOCX_ENTRIES", 2)
    client = epic23_app(fake_redis)
    token, request_id = _prepare_request(client)

    response = _upload(
        client,
        token,
        request_id,
        filename="trop-entrees.docx",
        content=_valid_docx([("word/styles.xml", "<styles/>")]),
    )

    assert response.status_code == 413
    assert list(upload_root.iterdir()) == []


def test_upload_refuse_docx_avec_taille_decompressee_excessive(
    epic23_app,
    fake_redis,
    upload_root,
    monkeypatch,
):
    monkeypatch.setattr(
        private_document_storage,
        "MAX_DOCX_UNCOMPRESSED_BYTES",
        128,
    )
    client = epic23_app(fake_redis)
    token, request_id = _prepare_request(client)

    response = _upload(
        client,
        token,
        request_id,
        filename="trop-volumineux.docx",
        content=_valid_docx(document_xml=(
            '<w:document xmlns:w="http://schemas.openxmlformats.org/'
            'wordprocessingml/2006/main"><w:body>'
            f'<w:t>{"x" * 256}</w:t>'
            "</w:body></w:document>"
        )),
    )

    assert response.status_code == 413
    assert list(upload_root.iterdir()) == []


def test_upload_exige_authentification_et_role_candidate(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    upload_root,
):
    client = epic23_app(fake_redis)
    _, request_id = _prepare_request(client)

    unauthenticated = client.post(
        f"/api/equivalences/{request_id}/documents",
        data={"document_type": "transcript"},
        files={"file": ("notes.pdf", b"%PDF-1.7\nx\n%%EOF\n", "application/pdf")},
    )
    assert unauthenticated.status_code == 401

    registration = register_candidate(client, "role-upload@example.com")
    set_user_role(
        sqlite_sessions,
        registration["user_id"],
        "responsable_nau",
    )
    non_candidate_token = login_candidate(client, "role-upload@example.com")[
        "access_token"
    ]
    forbidden = _upload(client, non_candidate_token, request_id)

    assert forbidden.status_code == 403
    assert list(upload_root.iterdir()) == []


def test_upload_refuse_dossier_autre_candidat_et_dossier_inexistant(
    epic23_app,
    fake_redis,
    upload_root,
):
    client = epic23_app(fake_redis)
    _, owner_request_id = _prepare_request(client, "owner-upload@example.com")
    other_token, _ = _prepare_request(client, "other-upload@example.com")

    other_owner = _upload(
        client,
        other_token,
        owner_request_id,
        content=b"invalid data",
    )
    missing = _upload(client, other_token, 999999, content=b"invalid data")

    assert other_owner.status_code == 404
    assert missing.status_code == 404
    assert list(upload_root.iterdir()) == []


def test_upload_nettoie_fichier_temporaire_si_ecriture_echoue(
    epic23_app,
    fake_redis,
    upload_root,
    monkeypatch,
):
    client = epic23_app(fake_redis)
    token, request_id = _prepare_request(client)

    def fail_write(destination, chunk):
        assert not destination.closed
        assert chunk
        raise OSError("simulated write failure")

    monkeypatch.setattr(
        PrivateDocumentStorage,
        "_write_chunk",
        staticmethod(fail_write),
    )
    response = _upload(client, token, request_id)

    assert response.status_code == 500
    assert list(upload_root.iterdir()) == []


def test_upload_nettoie_fichier_si_insertion_en_base_echoue(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    upload_root,
    monkeypatch,
):
    client = epic23_app(fake_redis)
    token, request_id = _prepare_request(client)

    def fail_commit(session):
        assert session.in_transaction()
        raise SQLAlchemyError("simulated database failure")

    monkeypatch.setattr(Session, "commit", fail_commit)
    response = _upload(client, token, request_id)

    assert response.status_code == 500
    assert list(upload_root.iterdir()) == []
    with sqlite_sessions() as db:
        assert db.query(EquivalenceDocument).count() == 0

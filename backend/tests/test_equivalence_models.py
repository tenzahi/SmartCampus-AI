import pytest
from sqlalchemy import create_engine, delete, event, null
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import (
    EquivalenceDocument,
    EquivalenceRequest,
    ExtractedCourse,
    User,
)


@compiles(JSONB, "sqlite")
def _compile_jsonb_for_sqlite(type_, compiler, **kwargs):
    return "JSON"


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    tables = [
        User.__table__,
        EquivalenceRequest.__table__,
        EquivalenceDocument.__table__,
        ExtractedCourse.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)

    try:
        with Session(engine) as session:
            assert session.connection().exec_driver_sql(
                "PRAGMA foreign_keys"
            ).scalar_one() == 1
            yield session
    finally:
        Base.metadata.drop_all(engine, tables=tables)
        engine.dispose()


def _create_user(session):
    user = User(email="candidate@example.test", password_hash="test-hash")
    session.add(user)
    session.flush()
    return user


def _create_request(session, user=None, **overrides):
    user = user or _create_user(session)
    values = {
        "user_id": user.id,
        "origin_institution": "Université Exemple",
        "origin_country": "Tunisie",
        "origin_degree": "Licence en informatique",
        "origin_level": "Licence",
        "graduation_year": None,
    }
    values.update(overrides)
    request = EquivalenceRequest(**values)
    session.add(request)
    session.flush()
    return request


def _create_document(session, request, **overrides):
    values = {
        "request_id": request.id,
        "document_type": "transcript",
        "original_filename": "releve.pdf",
        "storage_key": "opaque-storage-key",
        "size_bytes": 1024,
        "mime_type": "application/pdf",
        "sha256": "a" * 64,
    }
    values.update(overrides)
    document = EquivalenceDocument(**values)
    session.add(document)
    session.flush()
    return document


def test_creation_et_relations_bidirectionnelles_avec_valeurs_par_defaut(
    db_session,
):
    user = _create_user(db_session)
    request = EquivalenceRequest(
        user=user,
        origin_institution="Université Exemple",
        origin_country="Tunisie",
        origin_degree="Licence en informatique",
        origin_level="Licence",
    )
    document = EquivalenceDocument(
        request=request,
        document_type="transcript",
        original_filename="releve.pdf",
        storage_key="opaque-storage-key",
        size_bytes=1024,
        mime_type="application/pdf",
        sha256="a" * 64,
    )
    course = ExtractedCourse(
        document=document,
        course_name="Algorithmique",
        course_code="ALG101",
        credits=3,
        hours=42,
        grade=15,
    )

    db_session.add(request)
    db_session.flush()
    db_session.refresh(request)
    db_session.refresh(document)
    db_session.refresh(course)

    assert request.user is user
    assert document.request is request
    assert request.documents == [document]
    assert course.document is document
    assert document.extracted_courses == [course]
    assert request.status == "draft"
    assert document.status == "uploaded"
    assert course.correction_status == "pending"
    assert course.extracted_data == {}
    assert request.created_at is not None
    assert request.updated_at is not None
    assert document.created_at is not None
    assert document.updated_at is not None
    assert course.created_at is not None
    assert course.updated_at is not None


def test_champs_facultatifs_acceptent_null_et_champs_obligatoires_sont_non_nuls(
    db_session,
):
    request = _create_request(db_session, graduation_year=None)
    document = _create_document(db_session, request)
    course = ExtractedCourse(
        document_id=document.id,
        course_name=None,
        course_code=None,
        credits=None,
        hours=None,
        grade=None,
    )
    db_session.add(course)
    db_session.flush()

    assert request.graduation_year is None
    assert course.course_name is None
    assert course.course_code is None
    assert course.credits is None
    assert course.hours is None
    assert course.grade is None

    required_columns = {
        EquivalenceRequest.__table__: (
            "user_id",
            "origin_institution",
            "origin_country",
            "origin_degree",
            "origin_level",
            "status",
            "created_at",
            "updated_at",
        ),
        EquivalenceDocument.__table__: (
            "request_id",
            "document_type",
            "original_filename",
            "storage_key",
            "size_bytes",
            "mime_type",
            "sha256",
            "status",
            "created_at",
            "updated_at",
        ),
        ExtractedCourse.__table__: (
            "document_id",
            "extracted_data",
            "correction_status",
            "created_at",
            "updated_at",
        ),
    }
    for table, names in required_columns.items():
        assert all(not table.c[name].nullable for name in names)

    assert EquivalenceRequest.__table__.c.graduation_year.nullable
    for name in ("course_name", "course_code", "credits", "hours", "grade"):
        assert ExtractedCourse.__table__.c[name].nullable


@pytest.mark.parametrize(
    ("entity", "field"),
    [
        ("request", "user_id"),
        ("request", "origin_institution"),
        ("request", "origin_country"),
        ("request", "origin_degree"),
        ("request", "origin_level"),
        ("request", "status"),
        ("request", "created_at"),
        ("request", "updated_at"),
        ("document", "request_id"),
        ("document", "document_type"),
        ("document", "original_filename"),
        ("document", "storage_key"),
        ("document", "size_bytes"),
        ("document", "mime_type"),
        ("document", "sha256"),
        ("document", "status"),
        ("document", "created_at"),
        ("document", "updated_at"),
        ("course", "document_id"),
        ("course", "extracted_data"),
        ("course", "correction_status"),
        ("course", "created_at"),
        ("course", "updated_at"),
    ],
)
def test_champs_obligatoires_refusent_null(db_session, entity, field):
    if entity == "request":
        user = _create_user(db_session)
        table = EquivalenceRequest.__table__
        values = {
            "user_id": user.id,
            "origin_institution": "Université Exemple",
            "origin_country": "Tunisie",
            "origin_degree": "Licence en informatique",
            "origin_level": "Licence",
            "status": "draft",
        }
    elif entity == "document":
        request = _create_request(db_session)
        table = EquivalenceDocument.__table__
        values = {
            "request_id": request.id,
            "document_type": "transcript",
            "original_filename": "releve.pdf",
            "storage_key": "opaque-storage-key",
            "size_bytes": 1024,
            "mime_type": "application/pdf",
            "sha256": "a" * 64,
            "status": "uploaded",
        }
    else:
        request = _create_request(db_session)
        document = _create_document(db_session, request)
        table = ExtractedCourse.__table__
        values = {
            "document_id": document.id,
            "extracted_data": {},
            "correction_status": "pending",
        }

    values[field] = null() if field == "extracted_data" else None
    with pytest.raises(IntegrityError):
        db_session.execute(table.insert().values(**values))
    db_session.rollback()


@pytest.mark.parametrize(
    ("entity", "field", "invalid_value"),
    [
        ("request", "status", "unknown"),
        ("request", "graduation_year", 1899),
        ("document", "document_type", "unknown"),
        ("document", "status", "unknown"),
        ("document", "original_filename", ""),
        ("document", "storage_key", ""),
        ("document", "size_bytes", 0),
        ("document", "sha256", "short"),
        ("course", "correction_status", "unknown"),
        ("course", "credits", -1),
        ("course", "hours", -1),
    ],
)
def test_check_constraints_refusent_les_valeurs_invalides(
    db_session, entity, field, invalid_value
):
    if entity == "request":
        user = _create_user(db_session)
        values = {
            "user_id": user.id,
            "origin_institution": "Université Exemple",
            "origin_country": "Tunisie",
            "origin_degree": "Licence en informatique",
            "origin_level": "Licence",
        }
        values[field] = invalid_value
        record = EquivalenceRequest(**values)
    else:
        request = _create_request(db_session)
        if entity == "document":
            values = {
                "request_id": request.id,
                "document_type": "transcript",
                "original_filename": "releve.pdf",
                "storage_key": "opaque-storage-key",
                "size_bytes": 1024,
                "mime_type": "application/pdf",
                "sha256": "a" * 64,
            }
            values[field] = invalid_value
            record = EquivalenceDocument(**values)
        else:
            document = _create_document(db_session, request)
            values = {
                "document_id": document.id,
                "course_name": "Algorithmique",
                "credits": 3,
                "hours": 42,
            }
            values[field] = invalid_value
            record = ExtractedCourse(**values)

    db_session.add(record)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_storage_key_est_unique(db_session):
    request = _create_request(db_session)
    _create_document(db_session, request)
    duplicate = EquivalenceDocument(
        request_id=request.id,
        document_type="course_description",
        original_filename="descriptif.pdf",
        storage_key="opaque-storage-key",
        size_bytes=2048,
        mime_type="application/pdf",
        sha256="b" * 64,
    )

    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


@pytest.mark.parametrize("entity", ["request", "document", "course"])
def test_cles_etrangeres_refusent_les_references_inexistantes(
    db_session, entity
):
    if entity == "request":
        record = EquivalenceRequest(
            user_id=999,
            origin_institution="Université Exemple",
            origin_country="Tunisie",
            origin_degree="Licence en informatique",
            origin_level="Licence",
        )
    elif entity == "document":
        record = EquivalenceDocument(
            request_id=999,
            document_type="transcript",
            original_filename="releve.pdf",
            storage_key="opaque-storage-key",
            size_bytes=1024,
            mime_type="application/pdf",
            sha256="a" * 64,
        )
    else:
        record = ExtractedCourse(document_id=999)

    db_session.add(record)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


@pytest.mark.parametrize("entity", ["user", "request", "document"])
def test_suppression_parent_referencee_est_refusee(db_session, entity):
    user = _create_user(db_session)
    request = _create_request(db_session, user=user)
    document = _create_document(db_session, request)
    course = ExtractedCourse(document_id=document.id)
    db_session.add(course)
    db_session.flush()

    model, record_id = {
        "user": (User, user.id),
        "request": (EquivalenceRequest, request.id),
        "document": (EquivalenceDocument, document.id),
    }[entity]

    with pytest.raises(IntegrityError):
        db_session.execute(delete(model).where(model.id == record_id))
    db_session.rollback()

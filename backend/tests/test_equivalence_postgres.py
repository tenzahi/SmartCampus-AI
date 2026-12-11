from uuid import uuid4

import pytest
from sqlalchemy import inspect, null, text
from sqlalchemy.exc import IntegrityError

from app.db.models import (
    EquivalenceDocument,
    EquivalenceDecision,
    EquivalenceReport,
    EquivalenceRequest,
    ExtractedCourse,
    User,
)
from app.services.equivalence_comparison_service import (
    EquivalenceComparisonService,
)
from epic23_test_support import alembic_head


TABLE_MODELS = (
    EquivalenceRequest,
    EquivalenceDocument,
    ExtractedCourse,
    EquivalenceReport,
    EquivalenceDecision,
)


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


def _insert_user(connection):
    return connection.execute(
        User.__table__
        .insert()
        .values(
            email=f"equivalence-{uuid4().hex}@example.test",
            password_hash="test-hash",
            role="candidate",
            is_active=True,
        )
        .returning(User.id)
    ).scalar_one()


def _insert_request(connection, user_id, **overrides):
    values = {
        "user_id": user_id,
        "origin_institution": "Université Exemple",
        "origin_country": "Tunisie",
        "origin_degree": "Licence en informatique",
        "origin_level": "Licence",
    }
    values.update(overrides)
    return connection.execute(
        EquivalenceRequest.__table__.insert().values(**values).returning(
            EquivalenceRequest.id
        )
    ).scalar_one()


def _insert_document(connection, request_id, **overrides):
    values = {
        "request_id": request_id,
        "document_type": "transcript",
        "original_filename": "releve.pdf",
        "storage_key": f"storage-{uuid4().hex}",
        "size_bytes": 1024,
        "mime_type": "application/pdf",
        "sha256": "a" * 64,
    }
    values.update(overrides)
    return connection.execute(
        EquivalenceDocument.__table__.insert().values(**values).returning(
            EquivalenceDocument.id
        )
    ).scalar_one()


def _insert_course(connection, document_id, **overrides):
    values = {"document_id": document_id}
    values.update(overrides)
    return connection.execute(
        ExtractedCourse.__table__.insert().values(**values).returning(
            ExtractedCourse.id
        )
    ).scalar_one()


def _assert_integrity_error(connection, statement):
    with pytest.raises(IntegrityError):
        with connection.begin_nested():
            connection.execute(statement)


def test_schema_alembic_correspond_aux_modeles(test_postgres_engine):
    inspector = inspect(test_postgres_engine)
    with test_postgres_engine.connect() as connection:
        revision = connection.execute(
            text("SELECT version_num FROM public.alembic_version")
        ).scalar_one()
    assert revision == alembic_head()

    expected_tables = {model.__tablename__ for model in TABLE_MODELS}
    assert all(
        inspector.has_table(table_name, schema="public")
        for table_name in expected_tables
    )

    for model in TABLE_MODELS:
        table = model.__table__
        table_name = model.__tablename__
        actual_columns = {
            column["name"]: column
            for column in inspector.get_columns(table_name, schema="public")
        }
        assert set(actual_columns) == set(table.columns.keys())

        for name, expected in table.columns.items():
            actual = actual_columns[name]
            assert actual["nullable"] == expected.nullable
            assert (
                actual["type"].compile(dialect=test_postgres_engine.dialect)
                == expected.type.compile(dialect=test_postgres_engine.dialect)
            )

        expected_checks = {
            constraint.name
            for constraint in table.constraints
            if constraint.__class__.__name__ == "CheckConstraint"
        }
        actual_checks = {
            constraint["name"]
            for constraint in inspector.get_check_constraints(
                table_name, schema="public"
            )
        }
        assert actual_checks == expected_checks

        expected_foreign_keys = {
            (
                tuple(constraint.column_keys),
                list(constraint.elements)[0].column.table.name,
                (list(constraint.elements)[0].column.name,),
                (constraint.ondelete or "").upper(),
            )
            for constraint in table.foreign_key_constraints
        }
        actual_foreign_keys = {
            (
                tuple(constraint["constrained_columns"]),
                constraint["referred_table"],
                tuple(constraint["referred_columns"]),
                (constraint.get("options", {}).get("ondelete") or "").upper(),
            )
            for constraint in inspector.get_foreign_keys(
                table_name, schema="public"
            )
        }
        assert actual_foreign_keys == expected_foreign_keys

        expected_primary_key = tuple(
            column.name for column in table.primary_key.columns
        )
        actual_primary_key = tuple(
            inspector.get_pk_constraint(table_name, schema="public")[
                "constrained_columns"
            ]
        )
        assert actual_primary_key == expected_primary_key

        expected_unique = {
            (constraint.name, tuple(column.name for column in constraint.columns))
            for constraint in table.constraints
            if constraint.__class__.__name__ == "UniqueConstraint"
        }
        actual_unique = {
            (constraint["name"], tuple(constraint["column_names"]))
            for constraint in inspector.get_unique_constraints(
                table_name, schema="public"
            )
        }
        assert actual_unique == expected_unique

        expected_indexes = {
            (index.name, tuple(column.name for column in index.columns))
            for index in table.indexes
        }
        actual_indexes = {
            (index["name"], tuple(index["column_names"]))
            for index in inspector.get_indexes(table_name, schema="public")
            if not index.get("duplicates_constraint")
        }
        assert actual_indexes == expected_indexes


def test_comparaison_sa70_et_catalogue_utilise_la_session_postgres(
    postgres_sessions,
):
    with postgres_sessions() as db:
        db.execute(
            text(
                """
                CREATE TABLE programmes (
                    id INTEGER PRIMARY KEY,
                    etablissement VARCHAR(50),
                    nom VARCHAR(255) NOT NULL,
                    niveau VARCHAR(100),
                    description TEXT
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE programmes_pedagogiques (
                    id INTEGER PRIMARY KEY,
                    programme_id INTEGER NOT NULL,
                    specialite_id INTEGER,
                    nom VARCHAR(150) NOT NULL,
                    annee_academique VARCHAR(9) NOT NULL,
                    niveau_etude VARCHAR(50) NOT NULL,
                    description TEXT,
                    actif BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE matieres (
                    id INTEGER PRIMARY KEY,
                    programme_pedagogique_id INTEGER NOT NULL,
                    nom VARCHAR(150) NOT NULL,
                    code VARCHAR(30) NOT NULL,
                    description TEXT,
                    semestre INTEGER NOT NULL,
                    coefficient NUMERIC(4,2) NOT NULL DEFAULT 1,
                    volume_horaire NUMERIC(5,2) NOT NULL DEFAULT 0,
                    credits INTEGER NOT NULL DEFAULT 0,
                    actif BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
                )
                """
            )
        )
        user = User(
            email=f"comparison-{uuid4().hex}@example.test",
            password_hash="test-hash",
            role="candidate",
        )
        db.add(user)
        db.flush()
        request = EquivalenceRequest(
            user_id=user.id,
            origin_institution="Université Exemple",
            origin_country="Tunisie",
            origin_degree="Licence",
            origin_level="Licence",
        )
        db.add(request)
        db.flush()

        transcript = EquivalenceDocument(
            request_id=request.id,
            document_type="transcript",
            original_filename="releve.pdf",
            storage_key=f"transcript-{uuid4().hex}",
            size_bytes=128,
            mime_type="application/pdf",
            sha256="a" * 64,
            status="extracted",
        )
        failed_transcript = EquivalenceDocument(
            request_id=request.id,
            document_type="transcript",
            original_filename="releve-echoue.pdf",
            storage_key=f"failed-transcript-{uuid4().hex}",
            size_bytes=128,
            mime_type="application/pdf",
            sha256="b" * 64,
            status="failed",
        )
        description = EquivalenceDocument(
            request_id=request.id,
            document_type="course_description",
            original_filename="descriptif.pdf",
            storage_key=f"description-{uuid4().hex}",
            size_bytes=128,
            mime_type="application/pdf",
            sha256="c" * 64,
            status="extracted",
        )
        db.add_all([transcript, failed_transcript, description])
        db.flush()
        db.add_all(
            [
                ExtractedCourse(
                    document_id=transcript.id,
                    course_name="Algorithmique",
                    course_code="ALG101",
                    credits=5,
                    hours=45,
                    extracted_data={},
                    correction_status="confirmed",
                ),
                ExtractedCourse(
                    document_id=failed_transcript.id,
                    course_name="Cours non extrait",
                    course_code="BAD101",
                    credits=5,
                    hours=45,
                    extracted_data={},
                ),
                ExtractedCourse(
                    document_id=description.id,
                    course_name="Algorithmique",
                    course_code="ALG101",
                    extracted_data={
                        "description": "Algorithmes et complexité",
                    },
                ),
            ]
        )
        db.flush()
        db.execute(
            text(
                """
                INSERT INTO programmes
                    (id, etablissement, nom, niveau)
                VALUES
                    (31, 'IIT', 'Génie informatique', 'Ingénierie')
                """
            )
        )
        db.execute(
            text(
                """
                INSERT INTO programmes_pedagogiques
                    (id, programme_id, nom, annee_academique,
                     niveau_etude, actif)
                VALUES
                    (41, 31, 'Cycle ingénieur informatique', '2026-2027',
                     'ING1', TRUE)
                """
            )
        )
        db.execute(
            text(
                """
                INSERT INTO matieres
                    (id, programme_pedagogique_id, nom, code, description,
                     semestre, coefficient, volume_horaire, credits, actif)
                VALUES
                    (51, 41, 'Algorithmique', 'INFO101',
                     'Algorithmes et complexité', 1, 1, 45, 5, TRUE)
                """
            )
        )
        db.flush()

        result = EquivalenceComparisonService.compare_for_user(
            db,
            request.id,
            user.id,
            41,
        )

        assert result["status"] == "compared"
        assert result["candidate_course_count"] == 1
        assert result["overall_score"] == 100.0
        assert isinstance(result["overall_score"], float)
        assert result["comparisons"][0]["candidate_course_name"] == (
            "Algorithmique"
        )
        assert any(
            "relevés de notes non extraits" in warning
            for warning in result["warnings"]
        )


def test_defauts_serveur_et_jsonb_postgresql(pg_connection):
    user_id = _insert_user(pg_connection)
    request_id = pg_connection.execute(
        text(
            """
            INSERT INTO public.equivalence_requests
                (user_id, origin_institution, origin_country, origin_degree, origin_level)
            VALUES
                (:user_id, 'Université Exemple', 'Tunisie',
                 'Licence en informatique', 'Licence')
            RETURNING id, status, created_at, updated_at
            """
        ),
        {"user_id": user_id},
    ).one()
    assert request_id.status == "draft"
    assert request_id.created_at is not None
    assert request_id.updated_at is not None

    document = pg_connection.execute(
        text(
            """
            INSERT INTO public.equivalence_documents
                (request_id, document_type, original_filename, storage_key,
                 size_bytes, mime_type, sha256)
            VALUES
                (:request_id, 'transcript', 'releve.pdf', :storage_key,
                 1024, 'application/pdf', :sha256)
            RETURNING id, status, created_at, updated_at
            """
        ),
        {
            "request_id": request_id.id,
            "storage_key": f"storage-{uuid4().hex}",
            "sha256": "a" * 64,
        },
    ).one()
    assert document.status == "uploaded"
    assert document.created_at is not None
    assert document.updated_at is not None

    course = pg_connection.execute(
        text(
            """
            INSERT INTO public.extracted_courses (document_id)
            VALUES (:document_id)
            RETURNING id, correction_status, created_at, updated_at
            """
        ),
        {"document_id": document.id},
    ).one()
    assert course.correction_status == "pending"
    assert course.created_at is not None
    assert course.updated_at is not None
    assert pg_connection.execute(
        text(
            """
            SELECT extracted_data = '{}'::jsonb
            FROM public.extracted_courses
            WHERE id = :course_id
            """
        ),
        {"course_id": course.id},
    ).scalar_one()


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
def test_check_constraints_postgresql(
    pg_connection, entity, field, invalid_value
):
    user_id = _insert_user(pg_connection)
    if entity == "request":
        values = {
            "user_id": user_id,
            "origin_institution": "Université Exemple",
            "origin_country": "Tunisie",
            "origin_degree": "Licence en informatique",
            "origin_level": "Licence",
            field: invalid_value,
        }
        statement = EquivalenceRequest.__table__.insert().values(**values)
    else:
        request_id = _insert_request(pg_connection, user_id)
        if entity == "document":
            values = {
                "request_id": request_id,
                "document_type": "transcript",
                "original_filename": "releve.pdf",
                "storage_key": f"storage-{uuid4().hex}",
                "size_bytes": 1024,
                "mime_type": "application/pdf",
                "sha256": "a" * 64,
                field: invalid_value,
            }
            statement = EquivalenceDocument.__table__.insert().values(**values)
        else:
            document_id = _insert_document(pg_connection, request_id)
            values = {
                "document_id": document_id,
                "course_name": "Algorithmique",
                "credits": 3,
                "hours": 42,
                field: invalid_value,
            }
            statement = ExtractedCourse.__table__.insert().values(**values)

    _assert_integrity_error(pg_connection, statement)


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
def test_not_null_postgresql(pg_connection, entity, field):
    user_id = _insert_user(pg_connection)
    if entity == "request":
        table = EquivalenceRequest.__table__
        values = {
            "user_id": user_id,
            "origin_institution": "Université Exemple",
            "origin_country": "Tunisie",
            "origin_degree": "Licence en informatique",
            "origin_level": "Licence",
            "status": "draft",
        }
    elif entity == "document":
        request_id = _insert_request(pg_connection, user_id)
        table = EquivalenceDocument.__table__
        values = {
            "request_id": request_id,
            "document_type": "transcript",
            "original_filename": "releve.pdf",
            "storage_key": f"storage-{uuid4().hex}",
            "size_bytes": 1024,
            "mime_type": "application/pdf",
            "sha256": "a" * 64,
            "status": "uploaded",
        }
    else:
        request_id = _insert_request(pg_connection, user_id)
        document_id = _insert_document(pg_connection, request_id)
        table = ExtractedCourse.__table__
        values = {
            "document_id": document_id,
            "extracted_data": {},
            "correction_status": "pending",
        }

    values[field] = null()
    _assert_integrity_error(
        pg_connection,
        table.insert().values(**values),
    )


@pytest.mark.parametrize("entity", ["request", "document", "course"])
def test_foreign_keys_rejettent_les_references_inexistantes(
    pg_connection, entity
):
    if entity == "request":
        statement = EquivalenceRequest.__table__.insert().values(
            user_id=-1,
            origin_institution="Université Exemple",
            origin_country="Tunisie",
            origin_degree="Licence en informatique",
            origin_level="Licence",
        )
    elif entity == "document":
        statement = EquivalenceDocument.__table__.insert().values(
            request_id=-1,
            document_type="transcript",
            original_filename="releve.pdf",
            storage_key=f"storage-{uuid4().hex}",
            size_bytes=1024,
            mime_type="application/pdf",
            sha256="a" * 64,
        )
    else:
        statement = ExtractedCourse.__table__.insert().values(document_id=-1)

    _assert_integrity_error(pg_connection, statement)


def test_storage_key_est_unique_sur_postgresql(pg_connection):
    user_id = _insert_user(pg_connection)
    request_id = _insert_request(pg_connection, user_id)
    storage_key = f"storage-{uuid4().hex}"
    _insert_document(pg_connection, request_id, storage_key=storage_key)
    statement = EquivalenceDocument.__table__.insert().values(
        request_id=request_id,
        document_type="course_description",
        original_filename="descriptif.pdf",
        storage_key=storage_key,
        size_bytes=2048,
        mime_type="application/pdf",
        sha256="b" * 64,
    )

    _assert_integrity_error(pg_connection, statement)


@pytest.mark.parametrize("entity", ["user", "request", "document"])
def test_on_delete_restrict_postgresql(pg_connection, entity):
    user_id = _insert_user(pg_connection)
    request_id = _insert_request(pg_connection, user_id)
    document_id = _insert_document(pg_connection, request_id)
    _insert_course(pg_connection, document_id)

    target = {
        "user": (User.__table__, user_id),
        "request": (EquivalenceRequest.__table__, request_id),
        "document": (EquivalenceDocument.__table__, document_id),
    }
    table, record_id = target[entity]
    _assert_integrity_error(
        pg_connection,
        table.delete().where(table.c.id == record_id),
    )

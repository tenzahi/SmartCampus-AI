from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from app.core.exceptions import SmartCampusException
from app.db.models import (
    EquivalenceDocument,
    EquivalenceDecision,
    EquivalenceReport,
    EquivalenceRequest,
    ExtractedCourse,
    User,
)
from app.schemas.equivalence_report import (
    EquivalenceReportRead,
)
from app.services import equivalence_report_service as report_module
from app.services.equivalence_comparison_service import (
    EquivalenceComparisonService,
)
from app.services.equivalence_report_service import EquivalenceReportService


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
        EquivalenceReport.__table__,
        EquivalenceDecision.__table__,
    ]
    EquivalenceRequest.metadata.create_all(engine, tables=tables)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TABLE programmes (
                id INTEGER PRIMARY KEY,
                etablissement TEXT,
                nom TEXT NOT NULL,
                niveau TEXT,
                description TEXT
            )
            """
        )
        connection.exec_driver_sql(
            """
            CREATE TABLE programmes_pedagogiques (
                id INTEGER PRIMARY KEY,
                programme_id INTEGER NOT NULL,
                specialite_id INTEGER,
                nom TEXT NOT NULL,
                annee_academique TEXT NOT NULL,
                niveau_etude TEXT NOT NULL,
                description TEXT,
                actif BOOLEAN NOT NULL,
                created_at DATETIME,
                updated_at DATETIME
            )
            """
        )
        connection.exec_driver_sql(
            """
            CREATE TABLE matieres (
                id INTEGER PRIMARY KEY,
                programme_pedagogique_id INTEGER NOT NULL,
                nom TEXT NOT NULL,
                code TEXT NOT NULL,
                description TEXT,
                semestre INTEGER NOT NULL,
                coefficient NUMERIC NOT NULL,
                volume_horaire NUMERIC NOT NULL,
                credits INTEGER NOT NULL,
                actif BOOLEAN NOT NULL,
                created_at DATETIME,
                updated_at DATETIME
            )
            """
        )
    try:
        with Session(engine, expire_on_commit=False) as session:
            yield session
    finally:
        EquivalenceRequest.metadata.drop_all(engine, tables=tables)
        engine.dispose()


def _create_user(db_session, *, role="candidate", email="candidate@test.local"):
    user = User(
        email=email,
        password_hash="test-hash",
        role=role,
        full_name="Test Reviewer" if role == "responsable_nau" else "Candidate",
    )
    db_session.add(user)
    db_session.flush()
    return user


def _create_request(db_session, owner):
    request = EquivalenceRequest(
        user_id=owner.id,
        origin_institution="Université Exemple",
        origin_country="Tunisie",
        origin_degree="Licence",
        origin_level="Licence",
    )
    db_session.add(request)
    db_session.flush()
    return request


def _comparison(status="compared"):
    candidates = []
    official = []
    if status == "compared":
        candidates = [
            SimpleNamespace(
                id=1,
                course_name="Algorithmique",
                course_code="ALG101",
                credits=Decimal("5"),
                hours=Decimal("45"),
                extracted_data={},
                correction_status="confirmed",
            )
        ]
        official = [
            {
                "id": 10,
                "nom": "Algorithmique",
                "code": "INF101",
                "credits": 5,
                "volume_horaire": 45,
                "description": None,
                "competences": None,
            }
        ]
    return EquivalenceComparisonService.compare_course_sets(
        request_id=1,
        programme_pedagogique_id=12,
        programme_name="Cycle ingénieur - année 1",
        academic_year="2026-2027",
        candidate_courses=candidates,
        official_courses=official,
    )


def _generate(db_session, request, monkeypatch, *, comparison=None):
    result = comparison or _comparison()

    def fake_compare(db, request_id, user_id, programme_id):
        assert db is db_session
        assert request_id == request.id
        assert user_id == request.user_id
        assert programme_id == 12
        return result

    monkeypatch.setattr(
        report_module.EquivalenceComparisonService,
        "compare_for_user",
        staticmethod(fake_compare),
    )
    return EquivalenceReportService.generate_for_user(
        db_session,
        request.id,
        request.user_id,
        12,
    )


def test_generation_persiste_linstantane_sa71_et_son_statut_indicatif(
    db_session,
    monkeypatch,
):
    owner = _create_user(db_session)
    request = _create_request(db_session, owner)

    report = _generate(db_session, request, monkeypatch)
    db_session.refresh(report)
    payload = EquivalenceReportRead.model_validate(report)

    assert report.request_id == request.id
    assert report.programme_pedagogique_id == 12
    assert report.programme_name == "Cycle ingénieur - année 1"
    assert report.academic_year == "2026-2027"
    assert report.comparison_status == "compared"
    assert report.overall_score == Decimal("100.00")
    assert report.status == "à examiner"
    assert report.generated_at is not None
    assert payload.comparison.overall_score == 100
    assert payload.decision_history == []


def test_candidat_ne_peut_lire_que_les_rapports_de_son_dossier(
    db_session,
    monkeypatch,
):
    owner = _create_user(db_session)
    other = _create_user(
        db_session,
        email="other@test.local",
    )
    request = _create_request(db_session, owner)
    report = _generate(db_session, request, monkeypatch)

    with pytest.raises(SmartCampusException) as exc_info:
        EquivalenceReportService.get_for_user(
            db_session,
            request.id,
            report.id,
            other.id,
        )

    assert exc_info.value.status_code == 404


def test_decision_humaine_est_historisee_et_attribuee_au_responsable(
    db_session,
    monkeypatch,
):
    owner = _create_user(db_session)
    reviewer = _create_user(
        db_session,
        role="responsable_nau",
        email="reviewer@test.local",
    )
    request = _create_request(db_session, owner)
    report = _generate(db_session, request, monkeypatch)

    decided = EquivalenceReportService.decide(
        db_session,
        reviewer,
        report.id,
        "validé",
        "Vérification humaine effectuée.",
    )

    assert decided.status == "validé"
    assert decided.decision_by_user_id == reviewer.id
    assert decided.decision_at is not None
    assert decided.decision_comment == "Vérification humaine effectuée."
    assert len(decided.decisions) == 1
    assert decided.decisions[0].previous_status == "à examiner"
    assert decided.decisions[0].reviewer_user_id == reviewer.id
    assert decided.decisions[0].reviewer_email == reviewer.email


def test_un_candidat_ne_peut_pas_decider_sa_propre_equivalence(
    db_session,
    monkeypatch,
):
    owner = _create_user(db_session)
    request = _create_request(db_session, owner)
    report = _generate(db_session, request, monkeypatch)
    owner.role = "responsable_nau"

    with pytest.raises(SmartCampusException) as exc_info:
        EquivalenceReportService.decide(
            db_session,
            owner,
            report.id,
            "validé",
            None,
        )

    assert exc_info.value.status_code == 403
    assert report.status == "à examiner"
    assert report.decisions == []


def test_responsable_ne_peut_pas_valider_une_comparaison_insuffisante(
    db_session,
    monkeypatch,
):
    owner = _create_user(db_session)
    reviewer = _create_user(
        db_session,
        role="responsable_nau",
        email="reviewer@test.local",
    )
    request = _create_request(db_session, owner)
    report = _generate(
        db_session,
        request,
        monkeypatch,
        comparison=_comparison("insufficient_catalogue"),
    )

    with pytest.raises(SmartCampusException) as exc_info:
        EquivalenceReportService.decide(
            db_session,
            reviewer,
            report.id,
            "validé",
            None,
        )

    assert exc_info.value.status_code == 409
    assert report.status == "à examiner"
    assert report.decisions == []


def test_un_responsable_peut_refuser_un_rapport_insuffisant(
    db_session,
    monkeypatch,
):
    owner = _create_user(db_session)
    reviewer = _create_user(
        db_session,
        role="responsable_nau",
        email="reviewer@test.local",
    )
    request = _create_request(db_session, owner)
    report = _generate(
        db_session,
        request,
        monkeypatch,
        comparison=_comparison("insufficient_catalogue"),
    )

    decided = EquivalenceReportService.decide(
        db_session,
        reviewer,
        report.id,
        "refusé",
        None,
    )

    assert decided.status == "refusé"
    assert decided.overall_score is None
    assert len(decided.decisions) == 1


def test_integration_reelle_sa71_sa72_conserve_les_versions(
    db_session,
):
    owner = _create_user(db_session)
    request = _create_request(db_session, owner)
    transcript = EquivalenceDocument(
        request_id=request.id,
        document_type="transcript",
        original_filename="releve.pdf",
        storage_key="sa71-sa72-transcript",
        size_bytes=128,
        mime_type="application/pdf",
        sha256="a" * 64,
        status="extracted",
    )
    description = EquivalenceDocument(
        request_id=request.id,
        document_type="course_description",
        original_filename="descriptif.pdf",
        storage_key="sa71-sa72-description",
        size_bytes=128,
        mime_type="application/pdf",
        sha256="b" * 64,
        status="extracted",
    )
    db_session.add_all([transcript, description])
    db_session.flush()
    db_session.add_all(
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
                document_id=description.id,
                course_name="Algorithmique",
                course_code="ALG101",
                extracted_data={
                    "description": "Algorithmes et complexité",
                    "competencies": ["concevoir des algorithmes"],
                },
            ),
        ]
    )
    db_session.execute(
        text(
            """
            INSERT INTO programmes
                (id, etablissement, nom, niveau, description)
            VALUES (31, 'IIT', 'Génie informatique', 'Ingénierie', NULL)
            """
        )
    )
    db_session.execute(
        text(
            """
            INSERT INTO programmes_pedagogiques
                (id, programme_id, nom, annee_academique, niveau_etude,
                 description, actif)
            VALUES (41, 31, 'Cycle ingénieur informatique', '2026-2027',
                    'ING1', NULL, TRUE)
            """
        )
    )
    db_session.execute(
        text(
            """
            INSERT INTO matieres
                (id, programme_pedagogique_id, nom, code, description,
                 semestre, coefficient, volume_horaire, credits, actif)
            VALUES (51, 41, 'Algorithmique', 'INFO101',
                    'Algorithmes et complexité', 1, 1, 45, 5, TRUE)
            """
        )
    )
    db_session.flush()

    first = EquivalenceReportService.generate_for_user(
        db_session,
        request.id,
        owner.id,
        41,
    )
    second = EquivalenceReportService.generate_for_user(
        db_session,
        request.id,
        owner.id,
        41,
    )

    assert first.id != second.id
    assert first.comparison_status == "compared"
    assert second.comparison_status == "compared"
    assert first.overall_score == Decimal("100.00")
    assert second.overall_score == Decimal("100.00")
    assert first.comparison_data["overall_score"] == 100
    assert second.comparison_data["overall_score"] == 100

    listed = EquivalenceReportService.list_for_user(
        db_session,
        request.id,
        owner.id,
        skip=0,
        limit=100,
    )
    assert [report.id for report in listed] == [second.id, first.id]

    old = EquivalenceReportService.get_for_user(
        db_session,
        request.id,
        first.id,
        owner.id,
    )
    assert old.comparison_data["overall_score"] == 100


def test_decision_repetee_est_refusee_et_decision_opposee_est_historisee(
    db_session,
    monkeypatch,
):
    owner = _create_user(db_session)
    reviewer = _create_user(
        db_session,
        role="responsable_nau",
        email="reviewer@test.local",
    )
    request = _create_request(db_session, owner)
    report = _generate(db_session, request, monkeypatch)

    validated = EquivalenceReportService.decide(
        db_session,
        reviewer,
        report.id,
        "validé",
        "Première décision.",
    )
    assert validated.status == "validé"
    assert validated.decisions[0].previous_status == "à examiner"

    with pytest.raises(SmartCampusException) as exc_info:
        EquivalenceReportService.decide(
            db_session,
            reviewer,
            report.id,
            "validé",
            "Décision répétée.",
        )
    assert exc_info.value.status_code == 409

    refused = EquivalenceReportService.decide(
        db_session,
        reviewer,
        report.id,
        "refusé",
        "Décision corrigée.",
    )
    assert refused.status == "refusé"
    assert len(refused.decisions) == 2
    assert refused.decisions[0].previous_status == "à examiner"
    assert refused.decisions[1].previous_status == "validé"


@pytest.mark.parametrize(
    "comparison_status",
    ["no_candidate_courses", "insufficient_candidate_data"],
)
def test_decisions_interdites_sur_comparaisons_candidat_insuffisant(
    db_session,
    monkeypatch,
    comparison_status,
):
    owner = _create_user(db_session)
    reviewer = _create_user(
        db_session,
        role="responsable_nau",
        email="reviewer@test.local",
    )
    request = _create_request(db_session, owner)
    report = _generate(
        db_session,
        request,
        monkeypatch,
        comparison=_comparison(comparison_status),
    )

    with pytest.raises(SmartCampusException) as exc_info:
        EquivalenceReportService.decide(
            db_session,
            reviewer,
            report.id,
            "validé",
            None,
        )
    assert exc_info.value.status_code == 409


def test_pagination_rejets_limites_invalides(
    db_session,
    monkeypatch,
):
    owner = _create_user(db_session)
    request = _create_request(db_session, owner)

    with pytest.raises(SmartCampusException) as exc_info:
        EquivalenceReportService.list_for_user(
            db_session,
            request.id,
            owner.id,
            skip=-1,
            limit=50,
        )
    assert exc_info.value.status_code == 422

    with pytest.raises(SmartCampusException) as exc_info:
        EquivalenceReportService.list_for_user(
            db_session,
            request.id,
            owner.id,
            skip=0,
            limit=101,
        )
    assert exc_info.value.status_code == 422

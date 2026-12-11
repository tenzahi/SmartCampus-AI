from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from app.core.exceptions import SmartCampusException
from app.db.base import Base
from app.db.models import (
    EquivalenceDocument,
    EquivalenceRequest,
    ExtractedCourse,
    User,
)
from app.schemas.equivalence_comparison import EquivalenceComparisonRead
from app.services import equivalence_comparison_service as comparison_module
from app.services.equivalence_comparison_service import (
    EquivalenceComparisonService,
)


@compiles(JSONB, "sqlite")
def _compile_jsonb_for_sqlite(type_, compiler, **kwargs):
    return "JSON"


def _candidate(
    course_id=1,
    name="Algorithmique",
    *,
    code="ALG1",
    credits=5,
    hours=45,
    description=None,
    competencies=None,
    correction_status="confirmed",
):
    extracted_data = {}
    if description is not None:
        extracted_data["description"] = description
    if competencies is not None:
        extracted_data["competencies"] = competencies
    return SimpleNamespace(
        id=course_id,
        course_name=name,
        course_code=code,
        credits=Decimal(str(credits)) if credits is not None else None,
        hours=Decimal(str(hours)) if hours is not None else None,
        extracted_data=extracted_data,
        correction_status=correction_status,
    )


def _official(
    course_id=101,
    name="Algorithmique",
    *,
    code="INFO101",
    credits=5,
    hours=45,
    description=None,
    competencies=None,
):
    return {
        "id": course_id,
        "nom": name,
        "code": code,
        "credits": credits,
        "volume_horaire": hours,
        "description": description,
        "competences": competencies,
    }


def _compare(candidates, official):
    return EquivalenceComparisonService.compare_course_sets(
        request_id=5,
        programme_pedagogique_id=12,
        programme_name="Cycle ingénieur - année 1",
        academic_year="2026-2027",
        candidate_courses=candidates,
        official_courses=official,
    )


def test_correspondance_exacte_avec_score_explicable_sur_100():
    result = _compare(
        [_candidate(description="Structures de données")],
        [_official(description="Structures de données")],
    )

    match = result["comparisons"][0]
    assert result["status"] == "compared"
    assert result["overall_score"] == 100
    assert match["status"] == "matched"
    assert match["score"] == 100
    assert {criterion["criterion"] for criterion in match["criteria"]} == {
        "content",
        "competencies",
        "credits",
        "hours",
    }
    assert match["criteria"][1]["score"] is None
    assert result["decision_notice"].startswith("Résultat indicatif")
    assert sum(
        criterion["effective_weight"] for criterion in match["criteria"]
    ) == pytest.approx(1.0)
    assert EquivalenceComparisonRead.model_validate(result).overall_score == 100


def test_correspondance_partielle_sur_le_nom_et_les_valeurs():
    result = _compare(
        [
            _candidate(
                name="Programming fundamentals",
                credits=4,
                hours=45,
            )
        ],
        [
            _official(
                name="Fundamentals of programming and algorithms",
                credits=6,
                hours=60,
            )
        ],
    )

    match = result["comparisons"][0]
    assert match["status"] == "partial"
    assert 45 <= match["score"] < 80
    assert result["partial_count"] == 1
    assert match["candidate_course_id"] == 1


def test_competences_explicites_participent_au_score():
    result = _compare(
        [
            _candidate(
                credits=None,
                hours=None,
                competencies=["programmer", "analyser des algorithmes"],
            )
        ],
        [
            _official(
                credits=None,
                hours=None,
                competencies=["Analyser des algorithmes", "Programmer"],
            )
        ],
    )

    match = result["comparisons"][0]
    competency_score = next(
        criterion["score"]
        for criterion in match["criteria"]
        if criterion["criterion"] == "competencies"
    )
    assert competency_score == 100
    assert match["status"] == "matched"


def test_matiere_sans_similarite_est_signalee_manquante():
    result = _compare(
        [
            _candidate(
                name="Mécanique quantique",
                credits=5,
                hours=45,
            )
        ],
        [
            _official(
                name="Administration des systèmes",
                credits=5,
                hours=45,
            )
        ],
    )

    match = result["comparisons"][0]
    assert match["status"] == "missing"
    assert match["score"] == 0
    assert match["closest_candidate_content_score"] < 35
    assert result["missing_count"] == 1
    assert result["overall_score"] == 0


def test_donnees_incompletes_ne_produisent_pas_de_score_trompeur():
    result = _compare(
        [_candidate(name=None, credits=None, hours=None)],
        [_official(credits=5, hours=45)],
    )

    assert result["status"] == "insufficient_candidate_data"
    assert result["overall_score"] is None
    assert result["comparisons"][0]["status"] == "insufficient_data"
    assert result["incomplete_candidate_courses"][0]["candidate_course_id"] == 1


def test_dossier_sans_cours_candidats_ne_produit_pas_de_score():
    result = _compare([], [_official()])

    assert result["status"] == "no_candidate_courses"
    assert result["overall_score"] is None
    assert result["candidate_course_count"] == 0
    assert result["comparisons"][0]["status"] == "insufficient_data"


def test_une_matiere_sans_nom_ne_bloque_pas_les_autres():
    result = _compare(
        [
            _candidate(course_id=1),
            _candidate(
                course_id=2,
                name=None,
                code="UNKNOWN",
                credits=6,
                hours=60,
            ),
        ],
        [_official()],
    )

    assert result["status"] == "compared"
    assert result["overall_score"] == 100
    assert result["matched_count"] == 1
    assert result["candidate_course_count"] == 2
    assert [
        course["candidate_course_id"]
        for course in result["incomplete_candidate_courses"]
    ] == [2]


def test_affectation_un_a_un_evite_de_compter_un_cours_deux_fois():
    result = _compare(
        [_candidate()],
        [
            _official(course_id=101, name="Algorithmique"),
            _official(course_id=102, name="Algorithmique"),
        ],
    )

    assert result["matched_count"] == 1
    assert result["missing_count"] == 1
    assert len(
        [
            match
            for match in result["comparisons"]
            if match["candidate_course_id"] is not None
        ]
    ) == 1


def test_catalogue_vide_retourne_aucun_score():
    result = _compare([_candidate()], [])

    assert result["status"] == "insufficient_catalogue"
    assert result["overall_score"] is None
    assert result["official_course_count"] == 0
    assert len(result["unmatched_candidate_courses"]) == 1


def test_plus_de_cours_candidats_que_de_matieres_officielles():
    result = _compare(
        [
            _candidate(course_id=1, name="Algorithmique"),
            _candidate(
                course_id=2,
                name="Systèmes embarqués",
                credits=3,
                hours=30,
            ),
        ],
        [_official(course_id=101, name="Algorithmique")],
    )

    assert result["status"] == "compared"
    assert result["candidate_course_count"] == 2
    assert result["matched_count"] == 1
    assert result["overall_score"] == 100.0
    assert result["unmatched_candidate_courses"][0]["candidate_course_id"] == 2


def test_score_global_est_pondere_par_les_credits_officiels():
    result = comparison_module._weighted_overall_score(
        [{"score": 100.0}, {"score": 0.0}],
        [
            {"credits": Decimal("3")},
            {"credits": Decimal("1")},
        ],
    )

    assert result == 75.0


def test_score_global_est_un_float():
    result = comparison_module._weighted_overall_score(
        [{"score": 72.5}],
        [{"credits": Decimal("4")}],
    )

    assert isinstance(result, float)
    assert result == 72.5


class _EmptyRows:
    @staticmethod
    def all():
        return []


class _FakeSession:
    def __init__(self):
        self.statements = []

    def scalars(self, statement):
        self.statements.append(statement)
        return _EmptyRows()

    def execute(self, statement, params=None):
        self.statements.append(statement)
        return _EmptyRows()


def _patch_comparison_dependencies(
    monkeypatch,
    *,
    programme=None,
    parent=None,
    official=None,
):
    calls = {}

    def get_programme(programme_id, db=None):
        calls["programme_db"] = db
        return programme

    def get_parent(programme_id, db=None):
        calls["parent_db"] = db
        return parent

    def list_matieres(**kwargs):
        calls["matiere_db"] = kwargs.get("db")
        return official or []

    monkeypatch.setattr(
        comparison_module.EquivalenceService,
        "get_for_user",
        staticmethod(lambda db, request_id, user_id: SimpleNamespace(id=5)),
    )
    monkeypatch.setattr(
        comparison_module.ProgrammePedagogiqueService,
        "get_programme_pedagogique_by_id",
        staticmethod(get_programme),
    )
    monkeypatch.setattr(
        comparison_module.FormationService,
        "get_formation_by_id",
        staticmethod(get_parent),
    )
    monkeypatch.setattr(
        comparison_module.MatiereService,
        "list_matieres",
        staticmethod(list_matieres),
    )
    return calls


def _valid_programme(**overrides):
    return {
        "id": 12,
        "programme_id": 3,
        "nom": "Génie informatique - année 1",
        "niveau_etude": "ING1",
        "annee_academique": "2026-2027",
        "description": None,
        "actif": True,
        **overrides,
    }


def _valid_parent(**overrides):
    return {
        "id": 3,
        "nom": "Génie informatique",
        "niveau": "Ingénierie",
        "description": None,
        "etablissement": "IIT",
        **overrides,
    }


def test_programme_introuvable(monkeypatch):
    _patch_comparison_dependencies(
        monkeypatch,
        programme=None,
    )

    with pytest.raises(SmartCampusException) as error:
        EquivalenceComparisonService.compare_for_user(
            _FakeSession(),
            request_id=5,
            user_id=20,
            programme_pedagogique_id=12,
        )

    assert error.value.status_code == 404


def test_programme_inactif(monkeypatch):
    _patch_comparison_dependencies(
        monkeypatch,
        programme=_valid_programme(actif=False),
    )

    with pytest.raises(SmartCampusException) as error:
        EquivalenceComparisonService.compare_for_user(
            _FakeSession(),
            request_id=5,
            user_id=20,
            programme_pedagogique_id=12,
        )

    assert error.value.status_code == 409


def test_formation_parente_absente(monkeypatch):
    _patch_comparison_dependencies(
        monkeypatch,
        programme=_valid_programme(),
        parent=None,
    )

    with pytest.raises(SmartCampusException) as error:
        EquivalenceComparisonService.compare_for_user(
            _FakeSession(),
            request_id=5,
            user_id=20,
            programme_pedagogique_id=12,
        )

    assert error.value.status_code == 409


def test_programme_non_identifie_comme_cycle_ingenieur(monkeypatch):
    _patch_comparison_dependencies(
        monkeypatch,
        programme=_valid_programme(
            nom="Sciences informatiques - année 1",
            niveau_etude="Licence",
        ),
        parent=_valid_parent(nom="Sciences informatiques", niveau="Licence"),
    )

    with pytest.raises(SmartCampusException) as error:
        EquivalenceComparisonService.compare_for_user(
            _FakeSession(),
            request_id=5,
            user_id=20,
            programme_pedagogique_id=12,
        )

    assert error.value.status_code == 422


@pytest.mark.parametrize(
    ("programme", "parent", "official"),
    [
        (
            _valid_programme(description="Données de démonstration"),
            _valid_parent(),
            [],
        ),
        (
            _valid_programme(),
            _valid_parent(description="Jeu de démonstration"),
            [],
        ),
        (
            _valid_programme(),
            _valid_parent(
                nom="Cycle ingénieur (démo)",
                description="Parent utilisé pour tester le blocage.",
            ),
            [],
        ),
        (
            _valid_programme(),
            _valid_parent(),
            [_official(description="Matière de démonstration")],
        ),
    ],
)
def test_catalogue_de_demonstration_est_refuse(
    monkeypatch,
    programme,
    parent,
    official,
):
    _patch_comparison_dependencies(
        monkeypatch,
        programme=programme,
        parent=parent,
        official=official,
    )

    with pytest.raises(SmartCampusException) as error:
        EquivalenceComparisonService.compare_for_user(
            _FakeSession(),
            request_id=5,
            user_id=20,
            programme_pedagogique_id=12,
        )

    assert error.value.status_code == 409
    assert "démonstration" in error.value.detail


def test_dossier_non_proprietaire_est_refuse_avant_lecture_du_catalogue(
    monkeypatch,
):
    monkeypatch.setattr(
        comparison_module.EquivalenceService,
        "get_for_user",
        staticmethod(lambda db, request_id, user_id: None),
    )
    monkeypatch.setattr(
        comparison_module.ProgrammePedagogiqueService,
        "get_programme_pedagogique_by_id",
        staticmethod(
            lambda programme_id, db=None: pytest.fail(
                "Le catalogue ne doit pas être consulté."
            )
        ),
    )

    with pytest.raises(SmartCampusException) as error:
        EquivalenceComparisonService.compare_for_user(
            _FakeSession(),
            request_id=5,
            user_id=20,
            programme_pedagogique_id=12,
        )

    assert error.value.status_code == 404


def test_session_injectee_est_utilisee_pour_tous_les_catalogues(monkeypatch):
    db = _FakeSession()
    calls = _patch_comparison_dependencies(
        monkeypatch,
        programme=_valid_programme(),
        parent=_valid_parent(),
        official=[],
    )

    result = EquivalenceComparisonService.compare_for_user(
        db,
        request_id=5,
        user_id=20,
        programme_pedagogique_id=12,
    )

    assert result["status"] == "insufficient_catalogue"
    assert result["overall_score"] is None
    assert calls == {
        "programme_db": db,
        "parent_db": db,
        "matiere_db": db,
    }
    compiled_statements = [statement.compile() for statement in db.statements]
    transcript_query = next(
        statement
        for statement in compiled_statements
        if "extracted_courses.document_id" in str(statement)
        and "equivalence_documents.document_type" in str(statement)
    )
    assert "transcript" in transcript_query.params.values()
    assert "extracted" in transcript_query.params.values()


@pytest.fixture
def integrated_comparison_session():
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
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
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
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

    try:
        with Session(engine) as db:
            yield db
    finally:
        Base.metadata.drop_all(engine, tables=tables)
        engine.dispose()


def _integration_document(
    db,
    request_id,
    document_type,
    status,
    suffix,
):
    document = EquivalenceDocument(
        request_id=request_id,
        document_type=document_type,
        original_filename=f"{suffix}.pdf",
        storage_key=f"test-{suffix}",
        size_bytes=128,
        mime_type="application/pdf",
        sha256=(suffix.encode("utf-8").hex() + "0" * 64)[:64],
        status=status,
    )
    db.add(document)
    db.flush()
    return document


def test_comparaison_sa71_avec_catalogue_test_isole(
    integrated_comparison_session,
):
    db = integrated_comparison_session
    user = User(
        email="comparison-integration@example.test",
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
    other_request = EquivalenceRequest(
        user_id=user.id,
        origin_institution="Université Autre",
        origin_country="Tunisie",
        origin_degree="Licence",
        origin_level="Licence",
    )
    db.add_all([request, other_request])
    db.flush()

    transcript = _integration_document(
        db,
        request.id,
        "transcript",
        "extracted",
        "transcript-valid",
    )
    failed_transcript = _integration_document(
        db,
        request.id,
        "transcript",
        "failed",
        "transcript-failed",
    )
    description = _integration_document(
        db,
        request.id,
        "course_description",
        "extracted",
        "description-valid",
    )
    failed_description = _integration_document(
        db,
        request.id,
        "course_description",
        "failed",
        "description-failed",
    )
    other_transcript = _integration_document(
        db,
        other_request.id,
        "transcript",
        "extracted",
        "other-request",
    )
    db.add_all(
        [
            ExtractedCourse(
                document_id=transcript.id,
                course_name="Algorithmique [TEST SA-71 isolé]",
                course_code="ALG101_TEST",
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
                course_name="Algorithmique [TEST SA-71 isolé]",
                course_code="ALG101_TEST",
                extracted_data={
                    "description": "Algorithmes et complexité [TEST SA-71 isolé]",
                    "competencies": ["concevoir des algorithmes"],
                },
            ),
            ExtractedCourse(
                document_id=failed_description.id,
                course_name="Algorithmique [TEST SA-71 isolé]",
                course_code="ALG101_TEST",
                extracted_data={"description": "Donnée non fiable"},
            ),
            ExtractedCourse(
                document_id=other_transcript.id,
                course_name="Cours d'un autre dossier",
                course_code="OTHER101",
                credits=5,
                hours=45,
                extracted_data={},
            ),
        ]
    )
    db.flush()
    db.execute(
        text(
            """
            INSERT INTO programmes (id, etablissement, nom, niveau, description)
            VALUES
                (31, 'TEST SA-71', 'Cycle ingénieur [TEST SA-71 isolé]',
                 'Ingénierie', 'Catalogue synthétique réservé au test isolé.')
            """
        )
    )
    db.execute(
        text(
            """
            INSERT INTO programmes_pedagogiques
                (id, programme_id, nom, annee_academique, niveau_etude,
                 description, actif)
            VALUES
                (41, 31, 'Cycle ingénieur - 1ère année [TEST SA-71 isolé]',
                 '2026-2027', 'ING1',
                 'Données synthétiques; test isolé uniquement.', TRUE)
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
                (51, 41, 'Algorithmique [TEST SA-71 isolé]',
                 'INFO101_TEST',
                 'Algorithmes et complexité [TEST SA-71 isolé]',
                 1, 1, 45, 5, TRUE)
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
        "Algorithmique [TEST SA-71 isolé]"
    )
    content_criterion = next(
        item
        for item in result["comparisons"][0]["criteria"]
        if item["criterion"] == "content"
    )
    assert "descriptions" in content_criterion["explanation"]
    competency_criterion = next(
        item
        for item in result["comparisons"][0]["criteria"]
        if item["criterion"] == "competencies"
    )
    assert competency_criterion["score"] is None
    assert not any("ambigu" in warning for warning in result["warnings"])

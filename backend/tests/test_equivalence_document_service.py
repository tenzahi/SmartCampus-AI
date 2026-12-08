from dataclasses import replace
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import EquivalenceDocument, ExtractedCourse
from app.services import equivalence_document_service as document_service_module
from app.services.equivalence_course_parser import (
    AcademicCourseProposal,
    CourseEvidence,
)
from app.services.equivalence_document_service import (
    EquivalenceDocumentService,
)
from app.services.equivalence_extraction_service import (
    DocumentTextExtractionError,
)
from app.services.private_document_storage import StoredDocument


class MemorySession:
    def __init__(self):
        self.documents = {}
        self.courses = []
        self.pending_documents = []
        self.pending_courses = []
        self._committed_statuses = {}
        self._next_document_id = 1

    def add(self, instance):
        if isinstance(instance, EquivalenceDocument):
            self.pending_documents.append(instance)
        elif isinstance(instance, ExtractedCourse):
            self.pending_courses.append(instance)
        else:
            raise AssertionError(f"Unexpected model: {type(instance)!r}")

    def flush(self):
        for document in self.pending_documents:
            if document.id is None:
                document.id = self._next_document_id
                self._next_document_id += 1

    def refresh(self, instance):
        return None

    def commit(self):
        self.flush()
        for document in self.pending_documents:
            self.documents[document.id] = document
        self.pending_documents.clear()
        self.courses.extend(self.pending_courses)
        self.pending_courses.clear()
        self._committed_statuses = {
            document_id: document.status
            for document_id, document in self.documents.items()
        }

    def rollback(self):
        self.pending_documents.clear()
        self.pending_courses.clear()
        for document_id, status in self._committed_statuses.items():
            self.documents[document_id].status = status

    def get(self, model, identity):
        if model is EquivalenceDocument:
            return self.documents.get(identity)
        raise AssertionError(f"Unexpected model: {model!r}")


@pytest.fixture
def configured_service(monkeypatch):
    session = MemorySession()
    extraction_blocks = (SimpleNamespace(source="mock"),)
    evidence = CourseEvidence(
        source_text="CS101 Introduction to Computer Science 6 85",
        source="pdf_page",
        page_number=1,
        line_index=3,
    )
    proposal = AcademicCourseProposal(
        course_name="Introduction to Computer Science",
        course_code="CS101",
        credits=Decimal("6"),
        hours=Decimal("30"),
        grade=Decimal("85"),
        max_grade=Decimal("100"),
        coefficient=Decimal("1"),
        semester="Fall",
        teaching_period="1",
        academic_year="2025",
        grade_letter="A",
        evidence=(evidence,),
        ambiguous_fields=("semester",),
        ambiguity_reasons=("Semester inferred from section heading.",),
    )
    stored = StoredDocument(
        storage_key="a" * 32,
        original_filename="transcript.pdf",
        size_bytes=12,
        mime_type="application/pdf",
        sha256="b" * 64,
    )
    read_calls = []

    monkeypatch.setattr(
        document_service_module.EquivalenceService,
        "get_for_user",
        staticmethod(lambda db, request_id, user_id: SimpleNamespace(id=request_id)),
    )
    monkeypatch.setattr(
        document_service_module.PrivateDocumentStorage,
        "store",
        staticmethod(lambda source, filename: stored),
    )
    monkeypatch.setattr(
        document_service_module.PrivateDocumentStorage,
        "read",
        staticmethod(
            lambda storage_key: (
                read_calls.append(storage_key) or b"mock document bytes"
            )
        ),
    )
    monkeypatch.setattr(
        document_service_module.EquivalenceExtractionService,
        "extract_document",
        staticmethod(
            lambda content, mime_type: SimpleNamespace(
                blocks=extraction_blocks
            )
        ),
    )
    monkeypatch.setattr(
        document_service_module.EquivalenceCourseParser,
        "parse_with_metadata",
        staticmethod(lambda blocks: SimpleNamespace(proposals=(proposal,))),
    )

    return SimpleNamespace(
        session=session,
        stored=stored,
        proposal=proposal,
        extraction_blocks=extraction_blocks,
        read_calls=read_calls,
        source=BytesIO(b"uploaded bytes"),
    )


@pytest.mark.parametrize(
    ("filename", "mime_type", "block_source"),
    [
        ("transcript.pdf", "application/pdf", "pdf_page"),
        (
            "transcript.docx",
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document",
            "docx_paragraph",
        ),
        ("scanned.pdf", "application/pdf", "pdf_ocr"),
    ],
)
def test_upload_extrait_et_persiste_les_propositions(
    configured_service,
    monkeypatch,
    filename,
    mime_type,
    block_source,
):
    state = configured_service
    state.stored = StoredDocument(
        storage_key=state.stored.storage_key,
        original_filename=filename,
        size_bytes=12,
        mime_type=mime_type,
        sha256=state.stored.sha256,
    )
    proposal = replace(
        state.proposal,
        evidence=(
            replace(state.proposal.evidence[0], source=block_source),
        ),
    )
    extraction_calls = []
    monkeypatch.setattr(
        document_service_module.PrivateDocumentStorage,
        "store",
        staticmethod(lambda source, original_filename: state.stored),
    )
    monkeypatch.setattr(
        document_service_module.EquivalenceExtractionService,
        "extract_document",
        staticmethod(
            lambda content, actual_mime: (
                extraction_calls.append((content, actual_mime))
                or SimpleNamespace(
                    blocks=(SimpleNamespace(source=block_source),)
                )
            )
        ),
    )
    parser_calls = []
    monkeypatch.setattr(
        document_service_module.EquivalenceCourseParser,
        "parse_with_metadata",
        staticmethod(
            lambda blocks: (
                parser_calls.append(blocks)
                or SimpleNamespace(proposals=(proposal,))
            )
        ),
    )

    document = EquivalenceDocumentService.upload_for_user(
        state.session,
        request_id=7,
        user_id=11,
        document_type="transcript",
        source=state.source,
        original_filename=filename,
    )

    assert document.status == "extracted"
    assert state.session.documents[document.id] is document
    assert state.read_calls == [state.stored.storage_key]
    assert extraction_calls == [(b"mock document bytes", mime_type)]
    assert len(parser_calls) == 1
    assert parser_calls[0][0].source == block_source
    assert len(state.session.courses) == 1
    course = state.session.courses[0]
    assert course.document_id == document.id
    assert course.course_code == "CS101"
    assert course.course_name == "Introduction to Computer Science"
    assert course.credits == Decimal("6")
    assert course.hours == Decimal("30")
    assert course.grade == Decimal("85")
    assert course.correction_status == "pending"
    assert course.extracted_data["max_grade"] == "100"
    assert course.extracted_data["coefficient"] == "1"
    assert course.extracted_data["semester"] == "Fall"
    assert course.extracted_data["teaching_period"] == "1"
    assert course.extracted_data["academic_year"] == "2025"
    assert course.extracted_data["grade_letter"] == "A"
    assert course.extracted_data["evidence"][0]["source"] == block_source
    assert course.extracted_data["provenance"][0]["page_number"] == 1
    assert course.extracted_data["ambiguous_fields"] == ["semester"]


def test_aucun_cours_reconnu_marque_le_document_extrait(
    configured_service,
    monkeypatch,
):
    state = configured_service
    monkeypatch.setattr(
        document_service_module.EquivalenceCourseParser,
        "parse_with_metadata",
        staticmethod(lambda blocks: SimpleNamespace(proposals=())),
    )

    document = EquivalenceDocumentService.upload_for_user(
        state.session,
        request_id=7,
        user_id=11,
        document_type="transcript",
        source=state.source,
        original_filename="transcript.pdf",
    )

    assert document.status == "extracted"
    assert state.session.documents[document.id] is document
    assert state.session.courses == []


def test_erreur_extraction_conserve_le_document_et_marque_echec(
    configured_service,
    monkeypatch,
):
    state = configured_service
    removed_keys = []
    monkeypatch.setattr(
        document_service_module.EquivalenceExtractionService,
        "extract_document",
        staticmethod(
            lambda content, mime_type: (_ for _ in ()).throw(
                DocumentTextExtractionError("invalid test document")
            )
        ),
    )
    monkeypatch.setattr(
        document_service_module.PrivateDocumentStorage,
        "remove",
        staticmethod(removed_keys.append),
    )

    document = EquivalenceDocumentService.upload_for_user(
        state.session,
        request_id=7,
        user_id=11,
        document_type="transcript",
        source=state.source,
        original_filename="transcript.pdf",
    )

    assert document.status == "failed"
    assert state.session.documents[document.id] is document
    assert state.session.courses == []
    assert removed_keys == []


def test_erreur_de_parsing_conserve_le_document_et_marque_echec(
    configured_service,
    monkeypatch,
):
    state = configured_service
    monkeypatch.setattr(
        document_service_module.EquivalenceCourseParser,
        "parse_with_metadata",
        staticmethod(
            lambda blocks: (_ for _ in ()).throw(ValueError("parser failure"))
        ),
    )

    document = EquivalenceDocumentService.upload_for_user(
        state.session,
        request_id=7,
        user_id=11,
        document_type="transcript",
        source=state.source,
        original_filename="transcript.pdf",
    )

    assert document.status == "failed"
    assert state.session.documents[document.id] is document
    assert state.session.courses == []


def test_echec_du_commit_des_matieres_rollback_sans_supprimer_le_document(
    configured_service,
    monkeypatch,
):
    state = configured_service
    original_commit = state.session.commit
    commit_count = 0

    def fail_course_commit():
        nonlocal commit_count
        commit_count += 1
        if commit_count == 3:
            raise SQLAlchemyError("simulated course persistence failure")
        original_commit()

    monkeypatch.setattr(state.session, "commit", fail_course_commit)

    document = EquivalenceDocumentService.upload_for_user(
        state.session,
        request_id=7,
        user_id=11,
        document_type="transcript",
        source=state.source,
        original_filename="transcript.pdf",
    )

    assert document.status == "failed"
    assert state.session.documents[document.id] is document
    assert state.session.courses == []


def test_retraitement_apres_succes_ne_cree_pas_de_doublons(
    configured_service,
    monkeypatch,
):
    state = configured_service
    extraction_calls = []
    monkeypatch.setattr(
        document_service_module.EquivalenceExtractionService,
        "extract_document",
        staticmethod(
            lambda content, mime_type: (
                extraction_calls.append((content, mime_type))
                or SimpleNamespace(blocks=state.extraction_blocks)
            )
        ),
    )
    monkeypatch.setattr(
        document_service_module.EquivalenceCourseParser,
        "parse_with_metadata",
        staticmethod(lambda blocks: SimpleNamespace(proposals=(state.proposal,))),
    )

    document = EquivalenceDocumentService.upload_for_user(
        state.session,
        request_id=7,
        user_id=11,
        document_type="transcript",
        source=state.source,
        original_filename="transcript.pdf",
    )
    repeated = EquivalenceDocumentService._process_document(
        state.session,
        document.id,
    )

    assert repeated is document
    assert len(state.session.courses) == 1
    assert len(extraction_calls) == 1


def test_course_description_persiste_description_et_competences(
    configured_service,
    monkeypatch,
):
    state = configured_service
    evidence = CourseEvidence(
        source_text="Description: Structures de données",
        source="pdf_page",
        page_number=1,
        line_index=2,
    )
    proposals = (
        AcademicCourseProposal(
            course_name="Algorithmique",
            course_code="ALG101",
            grade=None,
            max_grade=None,
            coefficient=None,
            credits=None,
            hours=None,
            semester=None,
            academic_year=None,
            evidence=(evidence,),
            description="Structures de données et complexité.",
            competencies=("Analyser un algorithme", "Implémenter des graphes"),
        ),
        AcademicCourseProposal(
            course_name="Réseaux",
            course_code="NET101",
            grade=None,
            max_grade=None,
            coefficient=None,
            credits=None,
            hours=None,
            semester=None,
            academic_year=None,
            evidence=(evidence,),
            description="Architecture TCP/IP.",
            competencies=(),
        ),
    )
    monkeypatch.setattr(
        document_service_module.EquivalenceCourseParser,
        "parse_course_descriptions",
        staticmethod(lambda blocks: proposals),
    )

    document = EquivalenceDocumentService.upload_for_user(
        state.session,
        request_id=7,
        user_id=11,
        document_type="course_description",
        source=state.source,
        original_filename="descriptif.pdf",
    )

    assert document.status == "extracted"
    assert len(state.session.courses) == 2
    first, second = state.session.courses
    assert first.extracted_data["description"] == (
        "Structures de données et complexité."
    )
    assert first.extracted_data["competencies"] == [
        "Analyser un algorithme",
        "Implémenter des graphes",
    ]
    assert second.extracted_data["description"] == "Architecture TCP/IP."
    assert "competencies" not in second.extracted_data


def test_transcript_conserve_son_comportement_sans_champs_inventes(
    configured_service,
):
    state = configured_service

    document = EquivalenceDocumentService.upload_for_user(
        state.session,
        request_id=7,
        user_id=11,
        document_type="transcript",
        source=state.source,
        original_filename="transcript.pdf",
    )

    assert document.status == "extracted"
    course = state.session.courses[0]
    assert "description" not in course.extracted_data
    assert "competencies" not in course.extracted_data

import logging
from typing import BinaryIO, Literal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import SmartCampusException
from app.db.models import EquivalenceDocument, ExtractedCourse
from app.services.equivalence_course_parser import (
    AcademicCourseProposal,
    EquivalenceCourseParser,
)
from app.services.equivalence_extraction_service import (
    EquivalenceExtractionService,
)
from app.services.equivalence_service import EquivalenceService
from app.services.private_document_storage import PrivateDocumentStorage


logger = logging.getLogger(__name__)

DocumentType = Literal["transcript", "course_description"]


class EquivalenceDocumentService:
    @staticmethod
    def upload_for_user(
        db: Session,
        request_id: int,
        user_id: int,
        document_type: DocumentType,
        source: BinaryIO,
        original_filename: str | None,
    ) -> EquivalenceDocument:
        request = EquivalenceService.get_for_user(db, request_id, user_id)
        if request is None:
            raise SmartCampusException(
                "Dossier d'équivalence introuvable.",
                status_code=404,
            )

        stored = PrivateDocumentStorage.store(source, original_filename)
        document = EquivalenceDocument(
            request_id=request.id,
            document_type=document_type,
            original_filename=stored.original_filename,
            storage_key=stored.storage_key,
            size_bytes=stored.size_bytes,
            mime_type=stored.mime_type,
            sha256=stored.sha256,
        )
        try:
            db.add(document)
            db.flush()
            db.refresh(document)
            db.commit()
        except SQLAlchemyError as exc:
            try:
                db.rollback()
            except SQLAlchemyError:
                logger.exception(
                    "Erreur lors du rollback après échec de l'enregistrement "
                    "d'un document d'équivalence."
                )
            try:
                PrivateDocumentStorage.remove(stored.storage_key)
            except SmartCampusException as cleanup_exc:
                logger.exception(
                    "Échec de l'enregistrement et du nettoyage du document."
                )
                raise SmartCampusException(
                    "Erreur lors de l'enregistrement et du nettoyage du document.",
                    status_code=500,
                ) from cleanup_exc
            logger.exception(
                "Erreur lors de l'enregistrement d'un document d'équivalence."
            )
            raise SmartCampusException(
                "Erreur base de données lors de l'enregistrement du document.",
                status_code=500,
            ) from exc
        return EquivalenceDocumentService._process_document(db, document.id)

    @staticmethod
    def _process_document(
        db: Session,
        document_id: int,
    ) -> EquivalenceDocument:
        document = db.get(EquivalenceDocument, document_id)
        if document is None:
            raise SmartCampusException(
                "Document d'équivalence introuvable.",
                status_code=404,
            )
        if document.status in {"extracted", "processing", "rejected"}:
            return document

        storage_key = document.storage_key
        mime_type = document.mime_type
        document.status = "processing"
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception(
                "Impossible de démarrer le traitement du document id=%s.",
                document_id,
            )
            raise SmartCampusException(
                "Le document est enregistré, mais son traitement n'a pas pu "
                "démarrer.",
                status_code=500,
            ) from exc

        try:
            content = PrivateDocumentStorage.read(storage_key)
            extracted = EquivalenceExtractionService.extract_document(
                content,
                mime_type,
            )
            if document.document_type == "course_description":
                proposals = EquivalenceCourseParser.parse_course_descriptions(
                    extracted.blocks
                )
            else:
                proposals = EquivalenceCourseParser.parse_with_metadata(
                    extracted.blocks
                ).proposals
            courses = [
                EquivalenceDocumentService._course_from_proposal(
                    document_id,
                    proposal,
                )
                for proposal in proposals
            ]
        except Exception:
            logger.exception(
                "Échec de l'extraction ou du parsing du document id=%s.",
                document_id,
            )
            return EquivalenceDocumentService._mark_processing_failed(
                db,
                document_id,
            )

        try:
            for course in courses:
                db.add(course)
            document = db.get(EquivalenceDocument, document_id)
            if document is None:
                raise SmartCampusException(
                    "Document d'équivalence introuvable après traitement.",
                    status_code=500,
                )
            document.status = "extracted"
            db.commit()
        except SQLAlchemyError:
            logger.exception(
                "Échec de l'enregistrement des matières du document id=%s.",
                document_id,
            )
            return EquivalenceDocumentService._mark_processing_failed(
                db,
                document_id,
            )
        return document

    @staticmethod
    def _mark_processing_failed(
        db: Session,
        document_id: int,
    ) -> EquivalenceDocument:
        try:
            db.rollback()
            document = db.get(EquivalenceDocument, document_id)
            if document is None:
                raise SmartCampusException(
                    "Document d'équivalence introuvable après échec du "
                    "traitement.",
                    status_code=500,
                )
            document.status = "failed"
            db.commit()
            db.refresh(document)
            return document
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception(
                "Impossible d'enregistrer l'échec du traitement du "
                "document id=%s.",
                document_id,
            )
            raise SmartCampusException(
                "Le document est conservé, mais son statut de traitement "
                "n'a pas pu être enregistré.",
                status_code=500,
            ) from exc

    @staticmethod
    def _course_from_proposal(
        document_id: int,
        proposal: AcademicCourseProposal,
    ) -> ExtractedCourse:
        evidence = [
            {
                "source_text": item.source_text,
                "source": item.source,
                "page_number": item.page_number,
                "paragraph_index": item.paragraph_index,
                "table_index": item.table_index,
                "row_index": item.row_index,
                "line_index": item.line_index,
                "image_bbox": (
                    list(item.image_bbox) if item.image_bbox is not None else None
                ),
            }
            for item in proposal.evidence
        ]
        extracted_data = {
            "max_grade": (
                str(proposal.max_grade)
                if proposal.max_grade is not None
                else None
            ),
            "coefficient": (
                str(proposal.coefficient)
                if proposal.coefficient is not None
                else None
            ),
            "semester": proposal.semester,
            "teaching_period": proposal.teaching_period,
            "academic_year": proposal.academic_year,
            "grade_letter": proposal.grade_letter,
            "evidence": evidence,
            "provenance": [
                {
                    key: value
                    for key, value in item.items()
                    if key != "source_text"
                }
                for item in evidence
            ],
            "ambiguous_fields": list(proposal.ambiguous_fields),
            "ambiguity_reasons": list(proposal.ambiguity_reasons),
        }
        if proposal.description:
            extracted_data["description"] = proposal.description
        if proposal.competencies:
            extracted_data["competencies"] = list(proposal.competencies)
        return ExtractedCourse(
            document_id=document_id,
            course_name=proposal.course_name,
            course_code=proposal.course_code,
            credits=proposal.credits,
            hours=proposal.hours,
            grade=proposal.grade,
            extracted_data=extracted_data,
            correction_status="pending",
        )

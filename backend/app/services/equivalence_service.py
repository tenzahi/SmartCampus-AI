import logging

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import SmartCampusException
from app.db.models import (
    EquivalenceDocument,
    EquivalenceRequest,
    ExtractedCourse,
    User,
)
from app.schemas.equivalence import (
    EquivalenceReviewRequestRead,
    EquivalenceReviewRequestSummaryRead,
    EquivalenceRequestCreate,
    EquivalenceDocumentRead,
    ExtractedCourseRead,
    ExtractedCourseUpdate,
)
from app.schemas.equivalence_report import EquivalenceReportSummaryRead


EquivalenceReviewRequestRead.model_rebuild()


logger = logging.getLogger(__name__)


class EquivalenceService:
    @staticmethod
    def list_for_reviewer(
        db: Session,
        reviewer: User,
        request_status: str | None = None,
        candidate_search: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[EquivalenceReviewRequestSummaryRead]:
        EquivalenceService._require_reviewer(reviewer)
        EquivalenceService._validate_pagination(skip, limit)

        statement = (
            select(EquivalenceRequest)
            .join(User, EquivalenceRequest.user_id == User.id)
            .where(User.role == "candidate")
            .order_by(
                EquivalenceRequest.updated_at.desc(),
                EquivalenceRequest.id.desc(),
            )
            .offset(skip)
            .limit(limit)
        )
        if request_status:
            statement = statement.where(EquivalenceRequest.status == request_status)
        if candidate_search and candidate_search.strip():
            search = f"%{candidate_search.strip().lower()}%"
            statement = statement.where(
                or_(
                    User.email.ilike(search),
                    User.full_name.ilike(search),
                )
            )

        requests = list(db.scalars(statement).all())
        return [EquivalenceService._review_summary(request) for request in requests]

    @staticmethod
    def get_for_reviewer(
        db: Session,
        reviewer: User,
        request_id: int,
    ) -> EquivalenceReviewRequestRead:
        EquivalenceService._require_reviewer(reviewer)
        statement = (
            select(EquivalenceRequest)
            .join(User, EquivalenceRequest.user_id == User.id)
            .where(
                EquivalenceRequest.id == request_id,
                User.role == "candidate",
            )
        )
        request = db.scalar(statement)
        if request is None:
            raise SmartCampusException(
                "Dossier d'équivalence introuvable.",
                status_code=404,
            )

        documents = list(request.documents)
        courses = [
            EquivalenceService._to_extracted_course_read(course)
            for document in documents
            for course in document.extracted_courses
        ]
        return EquivalenceReviewRequestRead(
            **EquivalenceService._review_summary(request).model_dump(),
            documents=[EquivalenceDocumentRead.model_validate(document) for document in documents],
            courses=courses,
            reports=[
                EquivalenceReportSummaryRead.model_validate(report)
                for report in sorted(
                    request.reports,
                    key=lambda item: (item.generated_at, item.id),
                    reverse=True,
                )
            ],
        )

    @staticmethod
    def _review_summary(
        request: EquivalenceRequest,
    ) -> EquivalenceReviewRequestSummaryRead:
        candidate = request.user
        return EquivalenceReviewRequestSummaryRead(
            id=request.id,
            origin_institution=request.origin_institution,
            origin_country=request.origin_country,
            origin_degree=request.origin_degree,
            origin_level=request.origin_level,
            graduation_year=request.graduation_year,
            status=request.status,
            created_at=request.created_at,
            updated_at=request.updated_at,
            candidate_user_id=candidate.id,
            candidate_name=candidate.full_name or candidate.email,
            candidate_email=candidate.email,
            report_count=len(request.reports),
        )

    @staticmethod
    def _require_reviewer(reviewer: User) -> None:
        if reviewer.role != "responsable_nau":
            raise SmartCampusException(
                "Seul un responsable NAU peut consulter les dossiers d'équivalence.",
                status_code=403,
            )

    @staticmethod
    def _validate_pagination(skip: int, limit: int) -> None:
        if skip < 0 or limit < 1 or limit > 100:
            raise SmartCampusException(
                "Les paramètres de pagination sont invalides.",
                status_code=422,
            )

    @staticmethod
    def create_request(
        db: Session,
        user_id: int,
        payload: EquivalenceRequestCreate,
    ) -> EquivalenceRequest:
        request = EquivalenceRequest(
            user_id=user_id,
            **payload.model_dump(),
        )
        db.add(request)
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de la création d'un dossier d'équivalence.")
            raise SmartCampusException(
                message="Erreur base de données lors de la création du dossier.",
                status_code=500,
            ) from exc
        db.refresh(request)
        return request

    @staticmethod
    def list_for_user(db: Session, user_id: int) -> list[EquivalenceRequest]:
        statement = (
            select(EquivalenceRequest)
            .where(EquivalenceRequest.user_id == user_id)
            .order_by(
                EquivalenceRequest.created_at.desc(),
                EquivalenceRequest.id.desc(),
            )
        )
        return list(db.scalars(statement).all())

    @staticmethod
    def get_for_user(
        db: Session,
        request_id: int,
        user_id: int,
    ) -> EquivalenceRequest | None:
        statement = select(EquivalenceRequest).where(
            EquivalenceRequest.id == request_id,
            EquivalenceRequest.user_id == user_id,
        )
        return db.scalar(statement)

    @staticmethod
    def _to_extracted_course_read(course: ExtractedCourse) -> ExtractedCourseRead:
        extracted_data = course.extracted_data if isinstance(course.extracted_data, dict) else {}
        raw_description = extracted_data.get("description")
        description = raw_description if isinstance(raw_description, str) else None
        raw_competencies = extracted_data.get("competencies")
        competencies = (
            [str(item) for item in raw_competencies if isinstance(item, str) and item.strip()]
            if isinstance(raw_competencies, list)
            else []
        )
        return ExtractedCourseRead(
            id=course.id,
            document_id=course.document_id,
            course_name=course.course_name,
            course_code=course.course_code,
            credits=course.credits,
            hours=course.hours,
            grade=course.grade,
            description=description,
            competencies=competencies,
            correction_status=course.correction_status,
            created_at=course.created_at,
            updated_at=course.updated_at,
        )

    @staticmethod
    def list_courses_for_user(
        db: Session,
        request_id: int,
        user_id: int,
    ) -> list[ExtractedCourseRead]:
        request = EquivalenceService.get_for_user(db, request_id, user_id)
        if request is None:
            raise SmartCampusException(
                message="Dossier d'équivalence introuvable.",
                status_code=404,
            )

        statement = (
            select(ExtractedCourse)
            .join(
                EquivalenceDocument,
                ExtractedCourse.document_id == EquivalenceDocument.id,
            )
            .where(EquivalenceDocument.request_id == request.id)
            .order_by(ExtractedCourse.id.asc())
        )
        courses = list(db.scalars(statement).all())
        return [EquivalenceService._to_extracted_course_read(course) for course in courses]

    @staticmethod
    def update_course_for_user(
        db: Session,
        request_id: int,
        course_id: int,
        user_id: int,
        payload: ExtractedCourseUpdate,
    ) -> ExtractedCourseRead:
        request = EquivalenceService.get_for_user(db, request_id, user_id)
        if request is None:
            raise SmartCampusException(
                message="Dossier d'équivalence introuvable.",
                status_code=404,
            )

        statement = (
            select(ExtractedCourse)
            .join(
                EquivalenceDocument,
                ExtractedCourse.document_id == EquivalenceDocument.id,
            )
            .where(
                ExtractedCourse.id == course_id,
                EquivalenceDocument.request_id == request.id,
            )
        )
        course = db.scalar(statement)
        if course is None:
            raise SmartCampusException(
                message="Matière extraite introuvable.",
                status_code=404,
            )

        fields_set = payload.model_fields_set
        for field_name in ("course_name", "course_code", "credits", "hours", "grade"):
            if field_name in fields_set:
                setattr(course, field_name, getattr(payload, field_name))

        updated_data = dict(course.extracted_data) if isinstance(course.extracted_data, dict) else {}
        if "description" in fields_set:
            updated_data["description"] = payload.description
        if "competencies" in fields_set:
            updated_data["competencies"] = payload.competencies if payload.competencies is not None else []
        if "description" in fields_set or "competencies" in fields_set:
            course.extracted_data = updated_data

        course.correction_status = "corrected"
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de la mise à jour d'une matière extraite.")
            raise SmartCampusException(
                message="Erreur base de données lors de la mise à jour de la matière.",
                status_code=500,
            ) from exc
        db.refresh(course)
        return EquivalenceService._to_extracted_course_read(course)

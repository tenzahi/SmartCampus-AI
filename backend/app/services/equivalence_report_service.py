import logging
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import SmartCampusException
from app.db.models import (
    EquivalenceDecision,
    EquivalenceReport,
    EquivalenceRequest,
    User,
)
from app.schemas.equivalence_comparison import EquivalenceComparisonRead
from app.schemas.equivalence_report import (
    EquivalenceDecisionValue,
    EquivalenceReportStatus,
)
from app.services.equivalence_comparison_service import (
    EquivalenceComparisonService,
)
from app.services.equivalence_service import EquivalenceService


logger = logging.getLogger(__name__)
_REVIEWER_ROLE = "responsable_nau"
_DECISIONS = {"validé", "refusé"}


class EquivalenceReportService:
    @staticmethod
    def generate_for_user(
        db: Session,
        request_id: int,
        user_id: int,
        programme_pedagogique_id: int,
    ) -> EquivalenceReport:
        equivalence_request = EquivalenceService.get_for_user(
            db,
            request_id,
            user_id,
        )
        if equivalence_request is None:
            raise SmartCampusException(
                "Dossier d'équivalence introuvable.",
                status_code=404,
            )

        comparison = EquivalenceComparisonService.compare_for_user(
            db,
            request_id,
            user_id,
            programme_pedagogique_id,
        )
        snapshot = EquivalenceComparisonRead.model_validate(
            comparison
        ).model_dump(mode="json")
        score = comparison["overall_score"]
        report = EquivalenceReport(
            request_id=equivalence_request.id,
            programme_pedagogique_id=programme_pedagogique_id,
            programme_name=comparison["programme_name"],
            academic_year=comparison["academic_year"],
            comparison_status=comparison["status"],
            overall_score=Decimal(str(score)) if score is not None else None,
            comparison_data=snapshot,
            status="à examiner",
        )
        db.add(report)
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception(
                "Erreur lors de l'enregistrement du rapport d'équivalence."
            )
            raise SmartCampusException(
                "Erreur base de données lors de l'enregistrement du rapport.",
                status_code=500,
            ) from exc
        db.refresh(report)
        return report

    @staticmethod
    def list_for_user(
        db: Session,
        request_id: int,
        user_id: int,
        skip: int = 0,
        limit: int = 50,
    ) -> list[EquivalenceReport]:
        EquivalenceReportService._validate_pagination(skip, limit)
        EquivalenceReportService._require_request_owner(
            db,
            request_id,
            user_id,
        )
        statement = (
            select(EquivalenceReport)
            .options(selectinload(EquivalenceReport.decisions))
            .where(EquivalenceReport.request_id == request_id)
            .order_by(
                EquivalenceReport.generated_at.desc(),
                EquivalenceReport.id.desc(),
            )
            .offset(skip)
            .limit(limit)
        )
        return list(db.scalars(statement).all())

    @staticmethod
    def get_for_user(
        db: Session,
        request_id: int,
        report_id: int,
        user_id: int,
    ) -> EquivalenceReport:
        EquivalenceReportService._require_request_owner(
            db,
            request_id,
            user_id,
        )
        statement = (
            select(EquivalenceReport)
            .options(selectinload(EquivalenceReport.decisions))
            .where(
                EquivalenceReport.id == report_id,
                EquivalenceReport.request_id == request_id,
            )
        )
        report = db.scalar(statement)
        if report is None:
            raise SmartCampusException(
                "Rapport d'équivalence introuvable.",
                status_code=404,
            )
        return report

    @staticmethod
    def list_for_reviewer(
        db: Session,
        reviewer: User,
        report_status: EquivalenceReportStatus | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[EquivalenceReport]:
        EquivalenceReportService._validate_pagination(skip, limit)
        EquivalenceReportService._require_reviewer(reviewer)
        statement = (
            select(EquivalenceReport)
            .options(selectinload(EquivalenceReport.decisions))
            .order_by(
                EquivalenceReport.generated_at.desc(),
                EquivalenceReport.id.desc(),
            )
        )
        if report_status is not None:
            statement = statement.where(
                EquivalenceReport.status == report_status
            )
        statement = statement.offset(skip).limit(limit)
        return list(db.scalars(statement).all())

    @staticmethod
    def get_for_reviewer(
        db: Session,
        reviewer: User,
        report_id: int,
    ) -> EquivalenceReport:
        EquivalenceReportService._require_reviewer(reviewer)
        return EquivalenceReportService._get_report(db, report_id)

    @staticmethod
    def decide(
        db: Session,
        reviewer: User,
        report_id: int,
        decision: EquivalenceDecisionValue,
        comment: str | None,
    ) -> EquivalenceReport:
        EquivalenceReportService._require_reviewer(reviewer)
        if decision not in _DECISIONS:
            raise SmartCampusException(
                "Décision invalide.",
                status_code=422,
            )

        report = db.scalar(
            select(EquivalenceReport)
            .where(EquivalenceReport.id == report_id)
            .with_for_update()
        )
        if report is None:
            raise SmartCampusException(
                "Rapport d'équivalence introuvable.",
                status_code=404,
            )
        equivalence_request = db.get(
            EquivalenceRequest,
            report.request_id,
        )
        if (
            equivalence_request is None
            or equivalence_request.user_id == reviewer.id
        ):
            raise SmartCampusException(
                "Un candidat ne peut pas décider de sa propre équivalence.",
                status_code=403,
            )
        if report.status == decision:
            raise SmartCampusException(
                "Cette décision est identique au statut actuel du rapport.",
                status_code=409,
            )
        if decision == "validé" and (
            report.comparison_status != "compared"
            or report.overall_score is None
        ):
            raise SmartCampusException(
                "Ce rapport ne peut pas être validé car la comparaison "
                "ne dispose pas de données suffisantes.",
                status_code=409,
            )

        previous_status = report.status
        decided_at = datetime.now(timezone.utc)
        report.status = decision
        report.decision_by_user_id = reviewer.id
        report.decision_at = decided_at
        report.decision_comment = comment
        db.add(
            EquivalenceDecision(
                report_id=report.id,
                reviewer_user_id=reviewer.id,
                reviewer_name=reviewer.full_name or reviewer.email,
                reviewer_email=reviewer.email,
                previous_status=previous_status,
                decision=decision,
                comment=comment,
                created_at=decided_at,
            )
        )
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception(
                "Erreur lors de l'enregistrement de la décision "
                "d'équivalence."
            )
            raise SmartCampusException(
                "Erreur base de données lors de l'enregistrement de la "
                "décision.",
                status_code=500,
            ) from exc
        db.refresh(report, attribute_names=["decisions"])
        return EquivalenceReportService._get_report(db, report_id)

    @staticmethod
    def _require_request_owner(
        db: Session,
        request_id: int,
        user_id: int,
    ) -> EquivalenceRequest:
        equivalence_request = EquivalenceService.get_for_user(
            db,
            request_id,
            user_id,
        )
        if equivalence_request is None:
            raise SmartCampusException(
                "Dossier d'équivalence introuvable.",
                status_code=404,
            )
        return equivalence_request

    @staticmethod
    def _require_reviewer(reviewer: User) -> None:
        if reviewer.role != _REVIEWER_ROLE:
            raise SmartCampusException(
                "Seul un responsable NAU habilité peut consulter ou décider "
                "un rapport.",
                status_code=403,
            )

    @staticmethod
    def _validate_pagination(skip: int, limit: int) -> None:
        if skip < 0:
            raise SmartCampusException(
                "skip doit être >= 0.",
                status_code=422,
            )
        if limit < 1 or limit > 100:
            raise SmartCampusException(
                "limit doit être compris entre 1 et 100.",
                status_code=422,
            )

    @staticmethod
    def _get_report(db: Session, report_id: int) -> EquivalenceReport:
        statement = (
            select(EquivalenceReport)
            .options(selectinload(EquivalenceReport.decisions))
            .where(EquivalenceReport.id == report_id)
        )
        report = db.scalar(statement)
        if report is None:
            raise SmartCampusException(
                "Rapport d'équivalence introuvable.",
                status_code=404,
            )
        return report

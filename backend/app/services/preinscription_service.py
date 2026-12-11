import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import SmartCampusException
from app.db.models import Preinscription, User
from app.schemas.preinscription import (
    PreinscriptionCreate,
    PreinscriptionDecisionValue,
    PreinscriptionStatus,
    PreinscriptionUpdate,
)
from app.services.formation_service import FormationService
from app.services.specialite_service import SpecialiteRepository
from app.services.specialite_service import SpecialiteService


logger = logging.getLogger(__name__)

REQUIRED_SUBMISSION_FIELDS = (
    "first_name",
    "last_name",
    "email",
    "phone",
    "nationality",
    "education_level",
    "origin_institution",
)
ACTIVE_SUBMITTED_STATUSES = ("submitted", "under_review", "accepted")


class PreinscriptionService:
    @staticmethod
    def _validate_catalogue_targets(
        db: Session,
        programme_id: int,
        specialite_id: int | None,
    ) -> None:
        FormationService.get_formation_by_id(programme_id, db=db)
        if specialite_id is not None:
            specialite = SpecialiteService.get_specialite_by_id(specialite_id, db=db)
            if specialite.get("programme_id") != programme_id:
                raise SmartCampusException(
                    message="La spécialité sélectionnée n'appartient pas à cette formation.",
                    status_code=422,
                )

    @staticmethod
    def _ensure_no_active_duplicate(
        db: Session,
        user_id: int,
        programme_id: int,
        academic_year: str,
        *,
        exclude_id: int | None = None,
    ) -> None:
        statement = select(Preinscription).where(
            Preinscription.user_id == user_id,
            Preinscription.programme_id == programme_id,
            Preinscription.academic_year == academic_year,
            Preinscription.status.in_(ACTIVE_SUBMITTED_STATUSES),
        )
        if exclude_id is not None:
            statement = statement.where(Preinscription.id != exclude_id)
        existing = db.scalar(statement)
        if existing is not None:
            raise SmartCampusException(
                message=(
                    "Une préinscription active existe déjà pour cette formation "
                    "et cette année académique."
                ),
                status_code=409,
            )

    @staticmethod
    def create_draft(
        db: Session,
        user_id: int,
        payload: PreinscriptionCreate,
    ) -> Preinscription:
        PreinscriptionService._validate_catalogue_targets(
            db,
            payload.programme_id,
            payload.specialite_id,
        )
        PreinscriptionService._ensure_no_active_duplicate(
            db,
            user_id,
            payload.programme_id,
            payload.academic_year,
        )

        preinscription = Preinscription(
            user_id=user_id,
            status="draft",
            **payload.model_dump(),
        )
        db.add(preinscription)
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de la création d'un brouillon de préinscription.")
            raise SmartCampusException(
                message="Erreur base de données lors de la création de la préinscription.",
                status_code=500,
            ) from exc
        db.refresh(preinscription)
        return preinscription

    @staticmethod
    def list_for_user(db: Session, user_id: int) -> list[Preinscription]:
        statement = (
            select(Preinscription)
            .where(Preinscription.user_id == user_id)
            .order_by(Preinscription.created_at.desc(), Preinscription.id.desc())
        )
        return list(db.scalars(statement).all())

    @staticmethod
    def get_for_user(
        db: Session,
        preinscription_id: int,
        user_id: int,
    ) -> Preinscription:
        statement = select(Preinscription).where(
            Preinscription.id == preinscription_id,
            Preinscription.user_id == user_id,
        )
        preinscription = db.scalar(statement)
        if preinscription is None:
            raise SmartCampusException(
                message="Préinscription introuvable.",
                status_code=404,
            )
        return preinscription

    @staticmethod
    def update_draft(
        db: Session,
        preinscription_id: int,
        user_id: int,
        payload: PreinscriptionUpdate,
    ) -> Preinscription:
        preinscription = PreinscriptionService.get_for_user(
            db,
            preinscription_id,
            user_id,
        )
        if preinscription.status != "draft":
            raise SmartCampusException(
                message="Une préinscription déjà soumise ne peut plus être modifiée.",
                status_code=409,
            )

        fields_set = payload.model_fields_set
        new_programme_id = (
            payload.programme_id
            if "programme_id" in fields_set and payload.programme_id is not None
            else preinscription.programme_id
        )
        new_specialite_id = (
            payload.specialite_id
            if "specialite_id" in fields_set
            else preinscription.specialite_id
        )
        if "programme_id" in fields_set or "specialite_id" in fields_set:
            PreinscriptionService._validate_catalogue_targets(
                db,
                new_programme_id,
                new_specialite_id,
            )

        new_academic_year = (
            payload.academic_year
            if "academic_year" in fields_set and payload.academic_year is not None
            else preinscription.academic_year
        )
        if (
            new_programme_id != preinscription.programme_id
            or new_academic_year != preinscription.academic_year
        ):
            PreinscriptionService._ensure_no_active_duplicate(
                db,
                user_id,
                new_programme_id,
                new_academic_year,
                exclude_id=preinscription.id,
            )

        for field_name in fields_set:
            setattr(preinscription, field_name, getattr(payload, field_name))

        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de la mise à jour de la préinscription.")
            raise SmartCampusException(
                message="Erreur base de données lors de la mise à jour de la préinscription.",
                status_code=500,
            ) from exc
        db.refresh(preinscription)
        return preinscription

    @staticmethod
    def submit(
        db: Session,
        preinscription_id: int,
        user_id: int,
    ) -> Preinscription:
        preinscription = PreinscriptionService.get_for_user(
            db,
            preinscription_id,
            user_id,
        )
        if preinscription.status != "draft":
            raise SmartCampusException(
                message="Cette préinscription a déjà été soumise.",
                status_code=409,
            )

        missing = [
            field
            for field in REQUIRED_SUBMISSION_FIELDS
            if not (getattr(preinscription, field) or "").strip()
        ]
        if missing:
            raise SmartCampusException(
                message=(
                    "Champs obligatoires manquants pour la soumission : "
                    + ", ".join(missing)
                ),
                status_code=422,
            )

        PreinscriptionService._ensure_no_active_duplicate(
            db,
            user_id,
            preinscription.programme_id,
            preinscription.academic_year,
            exclude_id=preinscription.id,
        )

        preinscription.status = "submitted"
        preinscription.submitted_at = datetime.now(timezone.utc)
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de la soumission de la préinscription.")
            raise SmartCampusException(
                message="Erreur base de données lors de la soumission de la préinscription.",
                status_code=500,
            ) from exc
        db.refresh(preinscription)
        return preinscription

    @staticmethod
    def list_for_reviewer(
        db: Session,
        reviewer: User,
        status_filter: PreinscriptionStatus | None = "submitted",
        skip: int = 0,
        limit: int = 50,
    ) -> list[Preinscription]:
        if reviewer.role != "responsable_nau":
            raise SmartCampusException(
                message="Accès réservé aux responsables autorisés.",
                status_code=403,
            )
        statement = select(Preinscription)
        if status_filter is not None:
            statement = statement.where(Preinscription.status == status_filter)
        statement = (
            statement.order_by(Preinscription.created_at.desc(), Preinscription.id.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(db.scalars(statement).all())

    @staticmethod
    def get_for_reviewer(
        db: Session,
        reviewer: User,
        preinscription_id: int,
    ) -> dict:
        if reviewer.role != "responsable_nau":
            raise SmartCampusException(
                message="Accès réservé aux responsables autorisés.",
                status_code=403,
            )

        preinscription = db.get(Preinscription, preinscription_id)
        if preinscription is None:
            raise SmartCampusException(
                message="Préinscription introuvable.",
                status_code=404,
            )

        formation = FormationService.get_formation_by_id(
            preinscription.programme_id,
            db=db,
        )
        specialite = (
            SpecialiteRepository.get_row(preinscription.specialite_id, db=db)
            if preinscription.specialite_id is not None
            else None
        )

        return {
            "id": preinscription.id,
            "user_id": preinscription.user_id,
            "programme_id": preinscription.programme_id,
            "specialite_id": preinscription.specialite_id,
            "academic_year": preinscription.academic_year,
            "first_name": preinscription.first_name,
            "last_name": preinscription.last_name,
            "email": preinscription.email,
            "phone": preinscription.phone,
            "nationality": preinscription.nationality,
            "education_level": preinscription.education_level,
            "origin_institution": preinscription.origin_institution,
            "motivation": preinscription.motivation,
            "status": preinscription.status,
            "decision_comment": preinscription.decision_comment,
            "reviewed_by_user_id": preinscription.reviewed_by_user_id,
            "submitted_at": preinscription.submitted_at,
            "reviewed_at": preinscription.reviewed_at,
            "created_at": preinscription.created_at,
            "updated_at": preinscription.updated_at,
            "formation": formation,
            "specialite": specialite,
            "documents_available": False,
        }

    @staticmethod
    def decide(
        db: Session,
        reviewer: User,
        preinscription_id: int,
        decision: PreinscriptionDecisionValue,
        comment: str | None = None,
    ) -> Preinscription:
        if reviewer.role != "responsable_nau":
            raise SmartCampusException(
                message="Accès réservé aux responsables autorisés.",
                status_code=403,
            )
        preinscription = db.get(Preinscription, preinscription_id)
        if preinscription is None:
            raise SmartCampusException(
                message="Préinscription introuvable.",
                status_code=404,
            )
        if preinscription.user_id == reviewer.id:
            raise SmartCampusException(
                message="Un responsable ne peut pas statuer sur sa propre préinscription.",
                status_code=403,
            )
        if preinscription.status not in ("submitted", "under_review"):
            raise SmartCampusException(
                message="Seule une préinscription soumise peut recevoir une décision.",
                status_code=409,
            )

        preinscription.status = decision
        preinscription.decision_comment = comment
        preinscription.reviewed_by_user_id = reviewer.id
        preinscription.reviewed_at = datetime.now(timezone.utc)
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de l'enregistrement de la décision.")
            raise SmartCampusException(
                message="Erreur base de données lors de l'enregistrement de la décision.",
                status_code=500,
            ) from exc
        db.refresh(preinscription)
        return preinscription

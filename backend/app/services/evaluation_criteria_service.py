from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.database import engine
from app.core.exceptions import SmartCampusException
from app.db.base import Base


class EvaluationCriteriaRepository:
    """Repository for evaluation criteria using catalogue pattern."""

    table = "evaluation_criteria"

    columns = (
        "id",
        "name",
        "description",
        "max_score",
        "is_active",
        "created_at",
        "updated_at",
    )

    search_columns = ("name", "description")

    entity_label = "Critère d'évaluation"

    integrity_message = (
        "Un enregistrement de critère d'évaluation viole une contrainte "
        "d'intégrité."
    )

    database_message = (
        "Erreur base de données lors du traitement du critère d'évaluation."
    )

    @classmethod
    def _build_where(
        cls,
        conditions: dict[str, Any],
        exclude_id: Optional[int] = None,
    ) -> tuple[str, dict[str, Any]]:
        """Construire une clause WHERE à partir de conditions sûres."""
        clauses: list[str] = []
        params: dict[str, Any] = {}

        for key, value in conditions.items():
            if key not in cls.columns:
                raise ValueError(f"Colonne inconnue : {key}")
            if value is None:
                clauses.append(f"{key} IS NULL")
            else:
                clauses.append(f"{key} = :{key}")
                params[key] = value

        if exclude_id is not None:
            clauses.append("id != :exclude_id")
            params["exclude_id"] = exclude_id

        where_clause = " AND ".join(clauses) if clauses else "1=1"
        return where_clause, params

    @classmethod
    def list_criteria(
        cls,
        active_only: bool = True,
        q: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[dict]:
        """Lister les critères avec filtres optionnels."""
        if skip < 0:
            raise ValueError("skip doit être >= 0.")
        if limit < 1:
            raise ValueError("limit doit être >= 1.")

        where_conditions: dict[str, Any] = {}
        if active_only:
            where_conditions["is_active"] = True

        where_clause, params = cls._build_where(where_conditions)

        if q is not None and q.strip():
            params["q"] = f"%{q.strip()}%"
            search_parts = [
                f"LOWER(COALESCE({column}, '')) LIKE LOWER(:q)"
                for column in cls.search_columns
            ]
            if search_parts:
                where_clause = (
                    f"({where_clause}) AND ("
                    f"{' OR '.join(search_parts)})"
                )

        query = f"""
            SELECT
                {", ".join(cls.columns)}
            FROM {cls.table}
            WHERE {where_clause}
            ORDER BY id
            OFFSET :skip ROWS
            FETCH NEXT :limit ROWS ONLY
        """

        params["skip"] = skip
        params["limit"] = limit

        try:
            with engine.connect() as conn:
                rows = conn.execute(text(query), params).mappings().all()
                return [dict(row) for row in rows]
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc

    @classmethod
    def get_criteria(cls, criteria_id: int) -> Optional[dict]:
        """Récupérer un critère par son ID."""
        query = f"""
            SELECT
                {", ".join(cls.columns)}
            FROM {cls.table}
            WHERE id = :id
        """
        try:
            with engine.connect() as conn:
                row = conn.execute(text(query), {"id": criteria_id}).mappings().first()
                return dict(row) if row is not None else None
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc

    @classmethod
    def exists(
        cls,
        conditions: dict[str, Any],
        exclude_id: Optional[int] = None,
    ) -> bool:
        """Vérifier l'existence d'enregistrements."""
        where_clause, params = cls._build_where(conditions, exclude_id)
        query = f"""
            SELECT 1 AS found FROM {cls.table} WHERE {where_clause} LIMIT 1
        """
        try:
            with engine.connect() as conn:
                return conn.execute(text(query), params).first() is not None
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc

    @classmethod
    def insert_row(cls, values: dict) -> dict:
        """Insérer un nouveau critère."""
        data = {
            key: value
            for key, value in values.items()
            if key in cls.columns and key != "id"
        }
        if not data:
            raise ValueError("Aucune colonne à insérer.")

        columns_str = ", ".join(data.keys())
        placeholders = ", ".join(f":{key}" for key in data)
        query = f"""
            INSERT INTO {cls.table} ({columns_str})
            VALUES ({placeholders})
            RETURNING {", ".join(cls.columns)}
        """

        try:
            with engine.connect() as conn:
                try:
                    row = conn.execute(text(query), data).mappings().first()
                    if row is None:
                        raise SmartCampusException(
                            message=f"Création impossible pour {cls.entity_label}.",
                            status_code=500,
                        )
                    conn.commit()
                    return dict(row)
                except Exception:
                    conn.rollback()
                    raise
        except IntegrityError as exc:
            raise SmartCampusException(
                message=cls.integrity_message,
                status_code=409,
            ) from exc
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc

    @classmethod
    def update_row(cls, entity_id: int, values: dict) -> Optional[dict]:
        """Mettre à jour un critère existant."""
        data = {
            key: value
            for key, value in values.items()
            if key in cls.columns and key != "id"
        }
        if not data:
            return cls.get_row(entity_id)

        set_clause = ", ".join(f"{key} = :{key}" for key in data)
        set_clause += ", updated_at = CURRENT_TIMESTAMP"
        params = dict(data)
        params["id"] = entity_id
        query = f"""
            UPDATE {cls.table}
            SET {set_clause}
            WHERE id = :id
            RETURNING {", ".join(cls.columns)}
        """

        try:
            with engine.connect() as conn:
                try:
                    row = conn.execute(text(query), params).mappings().first()
                    conn.commit()
                    return dict(row) if row is not None else None
                except Exception:
                    conn.rollback()
                    raise
        except IntegrityError as exc:
            raise SmartCampusException(
                message=cls.integrity_message,
                status_code=409,
            ) from exc
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc

    @classmethod
    def toggle_active(cls, criteria_id: int) -> dict:
        """Activer ou désactiver un critère."""
        criteria = cls.get_criteria(criteria_id)
        if criteria is None:
            raise SmartCampusException(
                message=f"Critère d'évaluation ID {criteria_id} introuvable.",
                status_code=404,
            )

        new_active = not criteria["is_active"]
        return cls.update_row(criteria_id, {"is_active": new_active})

    @classmethod
    def soft_delete(cls, criteria_id: int) -> dict:
        """Désactiver un critère sans jamais le réactiver."""
        query = f"""
            UPDATE {cls.table}
            SET is_active = FALSE, updated_at = CURRENT_TIMESTAMP
            WHERE id = :id
            RETURNING {", ".join(cls.columns)}
        """
        try:
            with engine.connect() as conn:
                row = conn.execute(text(query), {"id": criteria_id}).mappings().first()
                if row is None:
                    raise SmartCampusException(
                        message=f"Critère d'évaluation ID {criteria_id} introuvable.",
                        status_code=404,
                    )
                conn.commit()
                return dict(row)
        except SmartCampusException:
            raise
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc

    @classmethod
    def get_row(cls, entity_id: int) -> Optional[dict]:
        """Récupérer un critère par ID."""
        return cls.get_criteria(entity_id)


class EvaluationCriteriaService:
    """Service for managing evaluation criteria."""

    entity_label = "Critère d'évaluation"

    @staticmethod
    def list_criteria(
        active_only: bool = True,
        q: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[dict]:
        return EvaluationCriteriaRepository.list_criteria(
            active_only=active_only,
            q=q,
            skip=skip,
            limit=limit,
        )

    @staticmethod
    def get_criteria(criteria_id: int) -> Optional[dict]:
        return EvaluationCriteriaRepository.get_criteria(criteria_id)

    @staticmethod
    def create_criteria(values: dict) -> dict:
        # Validation: name is required
        if not values.get("name") or not str(values["name"]).strip():
            raise SmartCampusException(
                message="Le nom du critère est requis.",
                status_code=400,
            )

        values.setdefault("is_active", True)

        return EvaluationCriteriaRepository.insert_row(values)

    @staticmethod
    def update_criteria(criteria_id: int, **kwargs) -> dict:
        # Récupérer l'existence d'abord
        existing = EvaluationCriteriaRepository.get_criteria(criteria_id)
        if existing is None:
            raise SmartCampusException(
                message=f"Critère d'évaluation ID {criteria_id} introuvable.",
                status_code=404,
            )

        # Filtrer uniquement les colonnes valides
        valid_data = {
            key: value
            for key, value in kwargs.items()
            if key in EvaluationCriteriaRepository.columns and key != "id"
        }

        # Valider les champs obligatoires : rejeter les valeurs vides ou composées uniquement d'espaces
        if "name" in valid_data:
            if not valid_data["name"] or not str(valid_data["name"]).strip():
                raise SmartCampusException(
                    message="Le nom du critère ne peut pas être vide.",
                    status_code=400,
                )
            valid_data["name"] = str(valid_data["name"]).strip()

        if not valid_data:
            return existing

        if "name" in valid_data and not str(valid_data["name"]).strip():
            raise SmartCampusException(
                message="Le nom du critère est requis.",
                status_code=400,
            )

        return EvaluationCriteriaRepository.update_row(criteria_id, valid_data)

    @staticmethod
    def toggle_active(criteria_id: int) -> dict:
        """Activer ou désactiver un critère."""
        criteria = EvaluationCriteriaRepository.get_criteria(criteria_id)
        if criteria is None:
            raise SmartCampusException(
                message=f"Critère d'évaluation ID {criteria_id} introuvable.",
                status_code=404,
            )

        new_active = not criteria["is_active"]
        return EvaluationCriteriaRepository.update_row(criteria_id, {"is_active": new_active})

    @staticmethod
    def delete_criteria(criteria_id: int) -> dict:
        """Soft delete: désactiver le critère au lieu de le supprimer.

        Ceci évite les références orphelines vers des evaluation_results.
        Une suppression logique fixe toujours is_active = FALSE."""
        criteria = EvaluationCriteriaRepository.get_criteria(criteria_id)
        if criteria is None:
            raise SmartCampusException(
                message=f"Critère d'évaluation ID {criteria_id} introuvable.",
                status_code=404,
            )
        return EvaluationCriteriaRepository.update_row(criteria_id, {"is_active": False})

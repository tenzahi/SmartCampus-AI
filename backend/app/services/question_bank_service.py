from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.database import engine
from app.core.exceptions import SmartCampusException
from app.db.base import Base


class QuestionBankRepository:
    """Repository for interview questions using catalogue pattern."""

    table = "interview_questions"

    columns = (
        "id",
        "text",
        "category",
        "type",
        "score_weight",
        "is_active",
        "created_at",
        "updated_at",
    )

    search_columns = ("text", "category")

    entity_label = "Question d'entretien"

    integrity_message = (
        "Un enregistrement de question d'entretien viole une contrainte "
        "d'intégrité."
    )

    database_message = (
        "Erreur base de données lors du traitement de la question d'entretien."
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
    def list_questions(
        cls,
        active_only: bool = True,
        category: Optional[str] = None,
        q: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[dict]:
        """Lister les questions avec filtres optionnels."""
        if skip < 0:
            raise ValueError("skip doit être >= 0.")
        if limit < 1:
            raise ValueError("limit doit être >= 1.")

        where_conditions: dict[str, Any] = {}
        if active_only:
            where_conditions["is_active"] = True
        if category is not None:
            where_conditions["category"] = category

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
    def get_question(cls, question_id: int) -> Optional[dict]:
        """Récupérer une question par son ID."""
        query = f"""
            SELECT
                {", ".join(cls.columns)}
            FROM {cls.table}
            WHERE id = :id
        """
        try:
            with engine.connect() as conn:
                row = conn.execute(text(query), {"id": question_id}).mappings().first()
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
        """Insérer une nouvelle question."""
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
        """Mettre à jour une question existante."""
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
    def delete_row(cls, entity_id: int) -> int:
        """Supprimer une question (soft delete via désactivation)."""
        # On utilise la désactivation plutôt que suppression pure
        # pour éviter les références orphelines vers des interview_answers
        return cls._soft_delete(entity_id)

    @classmethod
    def _soft_delete(cls, entity_id: int) -> dict:
        """Désactiver une question au lieu de la supprimer."""
        query = f"""
            UPDATE {cls.table}
            SET is_active = FALSE, updated_at = CURRENT_TIMESTAMP
            WHERE id = :id
            RETURNING {", ".join(cls.columns)}
        """
        try:
            with engine.connect() as conn:
                row = conn.execute(text(query), {"id": entity_id}).mappings().first()
                conn.commit()
                if row is None:
                    raise SmartCampusException(
                        message=f"Question d'entretien ID {entity_id} introuvable.",
                        status_code=404,
                    )
                return dict(row)
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc

    @classmethod
    def get_row(cls, entity_id: int) -> Optional[dict]:
        """Récupérer une question par ID."""
        return cls.get_question(entity_id)


class QuestionBankService:
    """Service for managing interview questions."""

    entity_label = "Question d'entretien"

    @staticmethod
    def list_questions(
        active_only: bool = True,
        category: Optional[str] = None,
        q: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[dict]:
        return QuestionBankRepository.list_questions(
            active_only=active_only,
            category=category,
            q=q,
            skip=skip,
            limit=limit,
        )

    @staticmethod
    def get_question(question_id: int) -> Optional[dict]:
        return QuestionBankRepository.get_question(question_id)

    @staticmethod
    def create_question(values: dict) -> dict:
        # Validation: text is required
        if not values.get("text") or not str(values["text"]).strip():
            raise SmartCampusException(
                message="Le texte de la question est requis.",
                status_code=400,
            )

        values.setdefault("is_active", True)
        values.setdefault("score_weight", 1.0)

        return QuestionBankRepository.insert_row(values)

    @staticmethod
    def update_question(question_id: int, **kwargs) -> dict:
        # Récupérer l'existence d'abord
        existing = QuestionBankRepository.get_question(question_id)
        if existing is None:
            raise SmartCampusException(
                message=f"Question d'entretien ID {question_id} introuvable.",
                status_code=404,
            )

        # Filtrer uniquement les colonnes valides
        valid_data = {
            key: value
            for key, value in kwargs.items()
            if key in QuestionBankRepository.columns and key != "id"
        }

        # Valider les champs obligatoires : rejeter les valeurs vides ou composées uniquement d'espaces
        if "text" in valid_data:
            if not valid_data["text"] or not str(valid_data["text"]).strip():
                raise SmartCampusException(
                    message="Le texte de la question ne peut pas être vide.",
                    status_code=400,
                )
            valid_data["text"] = str(valid_data["text"]).strip()

        if not valid_data:
            return existing

        if "text" in valid_data and not str(valid_data["text"]).strip():
            raise SmartCampusException(
                message="Le texte de la question est requis.",
                status_code=400,
            )

        return QuestionBankRepository.update_row(question_id, valid_data)

    @staticmethod
    def toggle_active(question_id: int) -> dict:
        """Activer ou désactiver une question."""
        question = QuestionBankRepository.get_question(question_id)
        if question is None:
            raise SmartCampusException(
                message=f"Question d'entretien ID {question_id} introuvable.",
                status_code=404,
            )

        new_active = not question["is_active"]
        return QuestionBankRepository.update_row(
            question_id, {"is_active": new_active}
        )

    @staticmethod
    def delete_question(question_id: int) -> dict:
        """Soft delete: désactiver la question au lieu de la supprimer.

        Ceci évite les références orphelines vers des interview_answers.
        Une suppression logique fixe toujours is_active = FALSE.
        Retourne une erreur 404 si la question n'existe pas."""
        question = QuestionBankRepository.get_question(question_id)
        if question is None:
            raise SmartCampusException(
                message=f"Question d'entretien ID {question_id} introuvable.",
                status_code=404,
            )
        return QuestionBankRepository._soft_delete(question_id)

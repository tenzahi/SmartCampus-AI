import json
from math import isfinite
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.database import engine
from app.core.exceptions import SmartCampusException


def _as_dict(value: Any) -> dict:
    """Normaliser une valeur JSON renvoyée par PostgreSQL ou SQLite."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except (TypeError, ValueError):
            return {}
    return {}


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


class InterviewEvaluationRepository:
    """Accès aux évaluations d'entretien et aux rapports de compétences."""

    evaluation_table = "interview_evaluations"
    score_table = "evaluation_criterion_scores"
    report_table = "competency_reports"
    session_table = "interview_sessions"
    answer_table = "interview_answers"
    question_table = "interview_questions"
    criteria_table = "evaluation_criteria"
    user_table = "users"

    database_message = (
        "Erreur base de données lors du traitement de l'évaluation."
    )

    # ------------------------------------------------------------------
    # Lectures
    # ------------------------------------------------------------------
    @classmethod
    def list_pending(cls, skip: int = 0, limit: int = 100) -> list[dict]:
        if skip < 0:
            raise ValueError("skip doit être >= 0.")
        if limit < 1:
            raise ValueError("limit doit être >= 1.")

        query = f"""
            SELECT
                s.id AS session_id,
                s.candidate_id,
                u.email AS candidate_email,
                u.full_name AS candidate_name,
                s.status,
                s.total_questions,
                s.created_at,
                s.updated_at AS completed_at,
                (
                    SELECT COUNT(*)
                    FROM {cls.answer_table} a
                    WHERE a.session_id = s.id
                ) AS answer_count
            FROM {cls.session_table} s
            JOIN {cls.user_table} u ON u.id = s.candidate_id
            LEFT JOIN {cls.evaluation_table} e ON e.session_id = s.id
            WHERE s.status = 'completed'
              AND e.id IS NULL
              AND (
                  SELECT COUNT(*)
                  FROM {cls.answer_table} a_pending
                  WHERE a_pending.session_id = s.id
              ) > 0
            ORDER BY s.updated_at DESC, s.id DESC
            LIMIT :limit OFFSET :skip
        """

        try:
            with engine.connect() as conn:
                rows = conn.execute(
                    text(query), {"skip": skip, "limit": limit}
                ).mappings().all()
                return [dict(row) for row in rows]
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc

    @classmethod
    def list_evaluations(
        cls,
        evaluator_id: Optional[int] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[dict]:
        if skip < 0:
            raise ValueError("skip doit être >= 0.")
        if limit < 1:
            raise ValueError("limit doit être >= 1.")

        conditions = ["1=1"]
        params: dict[str, Any] = {"skip": skip, "limit": limit}
        if evaluator_id is not None:
            conditions.append("e.evaluator_id = :evaluator_id")
            params["evaluator_id"] = evaluator_id

        query = f"""
            SELECT
                e.id,
                e.session_id,
                e.candidate_id,
                cu.email AS candidate_email,
                cu.full_name AS candidate_name,
                e.evaluator_id,
                eu.email AS evaluator_email,
                eu.full_name AS evaluator_name,
                e.overall_score,
                e.created_at,
                e.updated_at,
                (
                    SELECT r.id
                    FROM {cls.report_table} r
                    WHERE r.evaluation_id = e.id
                ) AS report_id
            FROM {cls.evaluation_table} e
            JOIN {cls.user_table} cu ON cu.id = e.candidate_id
            JOIN {cls.user_table} eu ON eu.id = e.evaluator_id
            WHERE {" AND ".join(conditions)}
            ORDER BY e.created_at DESC, e.id DESC
            LIMIT :limit OFFSET :skip
        """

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
    def _get_session_row(
        cls, conn: Any, session_id: int
    ) -> Optional[dict]:
        query = f"""
            SELECT
                s.id AS session_id,
                s.candidate_id,
                u.email AS candidate_email,
                u.full_name AS candidate_name,
                s.status,
                s.current_question_index,
                s.total_questions,
                s.created_at,
                s.updated_at AS completed_at
            FROM {cls.session_table} s
            JOIN {cls.user_table} u ON u.id = s.candidate_id
            WHERE s.id = :session_id
        """
        row = conn.execute(
            text(query), {"session_id": session_id}
        ).mappings().first()
        return dict(row) if row is not None else None

    @classmethod
    def _get_answers(
        cls, conn: Any, session_id: int
    ) -> list[dict]:
        query = f"""
            SELECT
                a.id AS answer_id,
                a.question_id,
                q.text AS question_text,
                q.category AS question_category,
                q.type AS question_type,
                q.score_weight AS question_score_weight,
                a.answer_text,
                a.created_at AS submitted_at
            FROM {cls.answer_table} a
            JOIN {cls.question_table} q ON q.id = a.question_id
            WHERE a.session_id = :session_id
            ORDER BY a.id
        """
        rows = conn.execute(
            text(query), {"session_id": session_id}
        ).mappings().all()
        return [dict(row) for row in rows]

    @classmethod
    def _get_active_criteria(cls, conn: Any) -> list[dict]:
        query = f"""
            SELECT
                id, name, description, max_score, is_active,
                created_at, updated_at
            FROM {cls.criteria_table}
            WHERE is_active = TRUE
            ORDER BY id
        """
        rows = conn.execute(text(query)).mappings().all()
        return [dict(row) for row in rows]

    @classmethod
    def _get_scores(
        cls, conn: Any, evaluation_id: int
    ) -> list[dict]:
        query = f"""
            SELECT
                id, evaluation_id, criterion_id, criterion_name,
                max_score, score, comment, created_at, updated_at
            FROM {cls.score_table}
            WHERE evaluation_id = :evaluation_id
            ORDER BY id
        """
        rows = conn.execute(
            text(query), {"evaluation_id": evaluation_id}
        ).mappings().all()
        return [dict(row) for row in rows]

    @classmethod
    def get_evaluation(cls, evaluation_id: int) -> Optional[dict]:
        query = f"""
            SELECT
                e.id,
                e.session_id,
                e.candidate_id,
                cu.email AS candidate_email,
                cu.full_name AS candidate_name,
                e.evaluator_id,
                eu.email AS evaluator_email,
                eu.full_name AS evaluator_name,
                e.overall_score,
                e.strengths,
                e.areas_for_improvement,
                e.comments,
                e.created_at,
                e.updated_at,
                (
                    SELECT r.id
                    FROM {cls.report_table} r
                    WHERE r.evaluation_id = e.id
                ) AS report_id
            FROM {cls.evaluation_table} e
            JOIN {cls.user_table} cu ON cu.id = e.candidate_id
            JOIN {cls.user_table} eu ON eu.id = e.evaluator_id
            WHERE e.id = :evaluation_id
        """
        try:
            with engine.connect() as conn:
                row = conn.execute(
                    text(query), {"evaluation_id": evaluation_id}
                ).mappings().first()
                if row is None:
                    return None
                result = dict(row)
                result["criterion_scores"] = cls._get_scores(
                    conn, evaluation_id
                )
                return result
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc

    @classmethod
    def get_workspace(cls, session_id: int) -> Optional[dict]:
        try:
            with engine.connect() as conn:
                session = cls._get_session_row(conn, session_id)
                if session is None:
                    return None

                answers = cls._get_answers(conn, session_id)
                criteria = cls._get_active_criteria(conn)
                existing = conn.execute(
                    text(
                        f"""
                        SELECT id FROM {cls.evaluation_table}
                        WHERE session_id = :session_id
                        """
                    ),
                    {"session_id": session_id},
                ).first()

                report_id = None
                if existing is not None:
                    report_row = conn.execute(
                        text(
                            f"""
                            SELECT id FROM {cls.report_table}
                            WHERE evaluation_id = :evaluation_id
                            """
                        ),
                        {"evaluation_id": existing[0]},
                    ).first()
                    report_id = report_row[0] if report_row else None

                return {
                    **session,
                    "answer_count": len(answers),
                    "answers": answers,
                    "criteria": criteria,
                    "already_evaluated": existing is not None,
                    "evaluation_id": existing[0] if existing else None,
                    "report_id": report_id,
                }
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc

    # ------------------------------------------------------------------
    # Écriture
    # ------------------------------------------------------------------
    @classmethod
    def _validate_scores(
        cls,
        payload_scores: list[Any],
        criteria: list[dict],
    ) -> tuple[list[dict], float]:
        if not criteria:
            raise SmartCampusException(
                message=(
                    "Aucun critère d'évaluation actif n'est disponible."
                ),
                status_code=400,
            )

        criteria_by_id = {int(item["id"]): item for item in criteria}
        normalized: list[dict] = []
        seen: set[int] = set()

        for raw in payload_scores:
            if isinstance(raw, dict):
                criterion_id = raw.get("criterion_id")
                score = raw.get("score")
                comment = raw.get("comment")
            else:
                criterion_id = getattr(raw, "criterion_id", None)
                score = getattr(raw, "score", None)
                comment = getattr(raw, "comment", None)

            if criterion_id is None:
                raise SmartCampusException(
                    message="Chaque note doit référencer un critère.",
                    status_code=400,
                )
            try:
                criterion_id = int(criterion_id)
            except (TypeError, ValueError) as exc:
                raise SmartCampusException(
                    message="Identifiant de critère invalide.",
                    status_code=400,
                ) from exc

            if criterion_id in seen:
                raise SmartCampusException(
                    message=(
                        "Un critère ne peut être noté qu'une seule fois."
                    ),
                    status_code=400,
                )
            seen.add(criterion_id)

            criterion = criteria_by_id.get(criterion_id)
            if criterion is None:
                raise SmartCampusException(
                    message=(
                        f"Le critère {criterion_id} est introuvable ou "
                        "inactif."
                    ),
                    status_code=400,
                )

            if isinstance(score, bool) or not isinstance(
                score, (int, float)
            ):
                raise SmartCampusException(
                    message="La note d'un critère doit être un nombre.",
                    status_code=400,
                )
            score = float(score)
            if not isfinite(score):
                raise SmartCampusException(
                    message="La note d'un critère doit être un nombre fini.",
                    status_code=400,
                )

            max_score = float(criterion["max_score"])
            if not isfinite(max_score) or max_score <= 0:
                raise SmartCampusException(
                    message=(
                        f"Le score maximum du critère {criterion_id} "
                        "est invalide."
                    ),
                    status_code=400,
                )
            if score < 0 or score > max_score:
                raise SmartCampusException(
                    message=(
                        "La note du critère "
                        f"« {criterion['name']} » doit être comprise "
                        f"entre 0 et {max_score:g}."
                    ),
                    status_code=400,
                )

            normalized.append(
                {
                    "criterion_id": criterion_id,
                    "criterion_name": criterion["name"],
                    "max_score": max_score,
                    "score": score,
                    "comment": comment,
                }
            )

        missing = [
            item for item in criteria if int(item["id"]) not in seen
        ]
        if missing:
            names = ", ".join(str(item["name"]) for item in missing)
            raise SmartCampusException(
                message=(
                    "Tous les critères actifs doivent être évalués. "
                    f"Critères manquants : {names}."
                ),
                status_code=400,
            )

        total_max = sum(item["max_score"] for item in normalized)
        total_score = sum(item["score"] for item in normalized)
        if total_max <= 0:
            raise SmartCampusException(
                message=(
                    "Impossible de calculer la note globale : les poids "
                    "des critères sont invalides."
                ),
                status_code=400,
            )

        overall = round((total_score / total_max) * 100, 2)
        overall = min(100.0, max(0.0, overall))
        return normalized, overall

    @classmethod
    def create_evaluation(
        cls,
        session_id: int,
        evaluator: Any,
        payload: dict,
    ) -> dict:
        try:
            with engine.begin() as conn:
                session = cls._get_session_row(conn, session_id)
                if session is None:
                    raise SmartCampusException(
                        message="Session d'entretien introuvable.",
                        status_code=404,
                    )

                if session["status"] != "completed":
                    raise SmartCampusException(
                        message=(
                            "Seul un entretien terminé peut être évalué."
                        ),
                        status_code=400,
                    )

                existing = conn.execute(
                    text(
                        f"""
                        SELECT id FROM {cls.evaluation_table}
                        WHERE session_id = :session_id
                        """
                    ),
                    {"session_id": session_id},
                ).first()
                if existing is not None:
                    raise SmartCampusException(
                        message=(
                            "Cet entretien a déjà fait l'objet d'une "
                            "évaluation."
                        ),
                        status_code=409,
                    )

                answer_count = conn.execute(
                    text(
                        f"""
                        SELECT COUNT(*) FROM {cls.answer_table}
                        WHERE session_id = :session_id
                        """
                    ),
                    {"session_id": session_id},
                ).scalar_one()
                if int(answer_count) == 0:
                    raise SmartCampusException(
                        message=(
                            "Impossible d'évaluer un entretien sans "
                            "réponse."
                        ),
                        status_code=400,
                    )

                criteria = cls._get_active_criteria(conn)
                scores, overall = cls._validate_scores(
                    payload.get("criterion_scores") or [],
                    criteria,
                )

                evaluation_row = conn.execute(
                    text(
                        f"""
                        INSERT INTO {cls.evaluation_table}
                            (
                                session_id, candidate_id, evaluator_id,
                                overall_score, strengths,
                                areas_for_improvement, comments
                            )
                        VALUES
                            (
                                :session_id, :candidate_id, :evaluator_id,
                                :overall_score, :strengths,
                                :areas_for_improvement, :comments
                            )
                        RETURNING
                            id, session_id, candidate_id, evaluator_id,
                            overall_score, strengths, areas_for_improvement,
                            comments, created_at, updated_at
                        """
                    ),
                    {
                        "session_id": session_id,
                        "candidate_id": session["candidate_id"],
                        "evaluator_id": evaluator.id,
                        "overall_score": overall,
                        "strengths": payload.get("strengths"),
                        "areas_for_improvement": payload.get(
                            "areas_for_improvement"
                        ),
                        "comments": payload.get("comments"),
                    },
                ).mappings().first()

                if evaluation_row is None:
                    raise SmartCampusException(
                        message="Impossible de créer l'évaluation.",
                        status_code=500,
                    )

                evaluation_id = int(evaluation_row["id"])
                score_rows: list[dict] = []
                score_query = text(
                    f"""
                    INSERT INTO {cls.score_table}
                        (
                            evaluation_id, criterion_id, criterion_name,
                            max_score, score, comment
                        )
                    VALUES
                        (
                            :evaluation_id, :criterion_id, :criterion_name,
                            :max_score, :score, :comment
                        )
                    RETURNING
                        id, evaluation_id, criterion_id, criterion_name,
                        max_score, score, comment, created_at, updated_at
                    """
                )
                for item in scores:
                    score_row = conn.execute(
                        score_query,
                        {
                            "evaluation_id": evaluation_id,
                            **item,
                        },
                    ).mappings().first()
                    if score_row is not None:
                        score_rows.append(dict(score_row))

                generated_at = evaluation_row["created_at"]
                report_data = {
                    "candidate": {
                        "id": session["candidate_id"],
                        "email": session["candidate_email"],
                        "full_name": session["candidate_name"],
                    },
                    "interview": {
                        "session_id": session_id,
                        "status": session["status"],
                        "total_questions": session["total_questions"],
                        "started_at": _iso(session["created_at"]),
                        "completed_at": _iso(session["completed_at"]),
                    },
                    "evaluator": {
                        "id": evaluator.id,
                        "email": getattr(evaluator, "email", None),
                        "full_name": getattr(evaluator, "full_name", None),
                    },
                    "evaluation": {
                        "overall_score": overall,
                        "strengths": payload.get("strengths"),
                        "areas_for_improvement": payload.get(
                            "areas_for_improvement"
                        ),
                        "comments": payload.get("comments"),
                    },
                    "criterion_scores": score_rows,
                    "generated_at": _iso(generated_at),
                }

                report_row = conn.execute(
                    text(
                        f"""
                        INSERT INTO {cls.report_table}
                            (
                                evaluation_id, session_id, candidate_id,
                                evaluator_id, overall_score, report_data
                            )
                        VALUES
                            (
                                :evaluation_id, :session_id, :candidate_id,
                                :evaluator_id, :overall_score, :report_data
                            )
                        RETURNING
                            id, evaluation_id, session_id, candidate_id,
                            evaluator_id, overall_score, report_data,
                            generated_at, created_at, updated_at
                        """
                    ),
                    {
                        "evaluation_id": evaluation_id,
                        "session_id": session_id,
                        "candidate_id": session["candidate_id"],
                        "evaluator_id": evaluator.id,
                        "overall_score": overall,
                        "report_data": json.dumps(
                            report_data, ensure_ascii=False, default=str
                        ),
                    },
                ).mappings().first()

                if report_row is None:
                    raise SmartCampusException(
                        message="Impossible de générer le rapport.",
                        status_code=500,
                    )

                result = dict(evaluation_row)
                result.update(
                    {
                        "candidate_email": session["candidate_email"],
                        "candidate_name": session["candidate_name"],
                        "evaluator_email": getattr(
                            evaluator, "email", None
                        ),
                        "evaluator_name": getattr(
                            evaluator, "full_name", None
                        ),
                        "report_id": report_row["id"],
                        "criterion_scores": score_rows,
                    }
                )
                return result

        except IntegrityError as exc:
            raise SmartCampusException(
                message=(
                    "Cet entretien a déjà fait l'objet d'une évaluation "
                    "ou une note de critère est en double."
                ),
                status_code=409,
            ) from exc
        except SmartCampusException:
            raise
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc

    # ------------------------------------------------------------------
    # Rapports
    # ------------------------------------------------------------------
    @classmethod
    def _report_row(
        cls, conn: Any, *, report_id: Optional[int] = None,
        session_id: Optional[int] = None,
    ) -> Optional[dict]:
        if report_id is None and session_id is None:
            raise ValueError("report_id ou session_id est requis.")

        condition = (
            "r.id = :report_id"
            if report_id is not None
            else "r.session_id = :session_id"
        )
        params = (
            {"report_id": report_id}
            if report_id is not None
            else {"session_id": session_id}
        )

        query = f"""
            SELECT
                r.id,
                r.evaluation_id,
                r.session_id,
                r.candidate_id,
                cu.email AS candidate_email,
                cu.full_name AS candidate_name,
                r.evaluator_id,
                eu.email AS evaluator_email,
                eu.full_name AS evaluator_name,
                r.overall_score,
                r.report_data,
                r.generated_at,
                r.created_at,
                r.updated_at,
                s.updated_at AS interview_completed_at
            FROM {cls.report_table} r
            JOIN {cls.user_table} cu ON cu.id = r.candidate_id
            JOIN {cls.user_table} eu ON eu.id = r.evaluator_id
            JOIN {cls.session_table} s ON s.id = r.session_id
            WHERE {condition}
        """
        row = conn.execute(text(query), params).mappings().first()
        return dict(row) if row is not None else None

    @classmethod
    def _serialize_report(cls, row: dict, scores: list[dict]) -> dict:
        report_data = _as_dict(row.get("report_data"))
        return {
            "id": row["id"],
            "evaluation_id": row["evaluation_id"],
            "session_id": row["session_id"],
            "candidate_id": row["candidate_id"],
            "candidate_email": row["candidate_email"],
            "candidate_name": row["candidate_name"],
            "evaluator_id": row["evaluator_id"],
            "evaluator_email": row["evaluator_email"],
            "evaluator_name": row["evaluator_name"],
            "overall_score": row["overall_score"],
            "criterion_scores": scores,
            "strengths": report_data.get("evaluation", {}).get(
                "strengths"
            ),
            "areas_for_improvement": report_data.get("evaluation", {}).get(
                "areas_for_improvement"
            ),
            "comments": report_data.get("evaluation", {}).get("comments"),
            "generated_at": row["generated_at"],
            "created_at": row["created_at"],
            "interview_completed_at": row.get("interview_completed_at"),
            "report_data": report_data,
        }

    @classmethod
    def get_report(cls, report_id: int) -> Optional[dict]:
        try:
            with engine.connect() as conn:
                row = cls._report_row(conn, report_id=report_id)
                if row is None:
                    return None
                scores = cls._get_scores(conn, row["evaluation_id"])
                return cls._serialize_report(row, scores)
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc

    @classmethod
    def get_report_by_session(cls, session_id: int) -> Optional[dict]:
        try:
            with engine.connect() as conn:
                row = cls._report_row(conn, session_id=session_id)
                if row is None:
                    return None
                scores = cls._get_scores(conn, row["evaluation_id"])
                return cls._serialize_report(row, scores)
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message=cls.database_message,
                status_code=500,
            ) from exc


class InterviewEvaluationService:
    """Service métier pour l'évaluation et les rapports de compétences."""

    @staticmethod
    def list_pending(skip: int = 0, limit: int = 100) -> list[dict]:
        """Liste les entretiens terminés en attente d'évaluation.

        Accessible aux responsables NAU et administrateurs via l'API.
        """
        return InterviewEvaluationRepository.list_pending(
            skip=skip, limit=limit
        )

    @staticmethod
    def list_evaluations(
        evaluator_id: Optional[int] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[dict]:
        return InterviewEvaluationRepository.list_evaluations(
            evaluator_id=evaluator_id, skip=skip, limit=limit
        )

    @staticmethod
    def get_workspace(session_id: int) -> dict:
        workspace = InterviewEvaluationRepository.get_workspace(session_id)
        if workspace is None:
            raise SmartCampusException(
                message="Session d'entretien introuvable.",
                status_code=404,
            )
        if workspace["status"] != "completed":
            raise SmartCampusException(
                message="Seul un entretien terminé peut être évalué.",
                status_code=400,
            )
        return workspace

    @staticmethod
    def create_evaluation(
        session_id: int,
        evaluator: Any,
        payload: dict,
    ) -> dict:
        return InterviewEvaluationRepository.create_evaluation(
            session_id=session_id,
            evaluator=evaluator,
            payload=payload,
        )

    @staticmethod
    def get_evaluation(evaluation_id: int, user: Any) -> dict:
        evaluation = InterviewEvaluationRepository.get_evaluation(
            evaluation_id
        )
        if evaluation is None:
            raise SmartCampusException(
                message="Évaluation introuvable.",
                status_code=404,
            )
        ensure_evaluation_access(evaluation, user)
        return evaluation

    @staticmethod
    def get_report(report_id: int, user: Any) -> dict:
        report = InterviewEvaluationRepository.get_report(report_id)
        if report is None:
            raise SmartCampusException(
                message="Rapport de compétences introuvable.",
                status_code=404,
            )
        ensure_report_access(report, user)
        return report

    @staticmethod
    def get_report_by_session(session_id: int, user: Any) -> dict:
        report = InterviewEvaluationRepository.get_report_by_session(
            session_id
        )
        if report is None:
            raise SmartCampusException(
                message="Rapport de compétences introuvable pour cet entretien.",
                status_code=404,
            )
        ensure_report_access(report, user)
        return report


def ensure_evaluation_access(evaluation: dict, user: Any) -> None:
    """Un administrateur ou l'évaluateur propriétaire peut consulter."""
    if getattr(user, "role", None) == "admin":
        return
    if evaluation.get("evaluator_id") != getattr(user, "id", None):
        raise SmartCampusException(
            message="Accès refusé à cette évaluation.",
            status_code=403,
        )


def ensure_report_access(report: dict, user: Any) -> None:
    """Un administrateur ou l'évaluateur propriétaire peut consulter."""
    if getattr(user, "role", None) == "admin":
        return
    if report.get("evaluator_id") != getattr(user, "id", None):
        raise SmartCampusException(
            message="Accès refusé à ce rapport.",
            status_code=403,
        )

from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.database import engine
from app.core.exceptions import SmartCampusException


class InterviewRepository:
    """Repository for interview sessions and answers using catalogue pattern."""

    session_table = "interview_sessions"
    answer_table = "interview_answers"
    question_table = "interview_questions"

    @classmethod
    def create_session(cls, candidate_id: int) -> dict:
        """Créer une nouvelle session d'entretien."""
        # Get count of active questions
        questions_query = f"""
            SELECT COUNT(*) as count FROM {cls.question_table}
            WHERE is_active = TRUE
        """

        try:
            with engine.connect() as conn:
                # Count active questions
                result = conn.execute(text(questions_query)).mappings().first()
                total_questions = result["count"] if result else 0

                if total_questions == 0:
                    raise SmartCampusException(
                        message="Aucune question active disponible pour l'entretien.",
                        status_code=400,
                    )

                existing_query = f"""
                    SELECT id
                    FROM {cls.session_table}
                    WHERE candidate_id = :candidate_id
                      AND status = 'in_progress'
                    LIMIT 1
                """
                if conn.execute(
                    text(existing_query), {"candidate_id": candidate_id}
                ).first():
                    raise SmartCampusException(
                        message="Une session d'entretien est déjà en cours.",
                        status_code=409,
                    )

                # Create session
                session_query = f"""
                    INSERT INTO {cls.session_table}
                    (candidate_id, status, current_question_index, total_questions)
                    VALUES (:candidate_id, :status, :current_index, :total_questions)
                    RETURNING id, candidate_id, status, current_question_index,
                              total_questions, created_at, updated_at
                """

                session_result = conn.execute(text(session_query), {
                    "candidate_id": candidate_id,
                    "status": "in_progress",
                    "current_index": 0,
                    "total_questions": total_questions
                }).mappings().first()

                if not session_result:
                    raise SmartCampusException(
                        message="Impossible de créer la session d'entretien.",
                        status_code=500,
                    )

                conn.commit()
                return dict(session_result)

        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message="Erreur base de données lors de la création de la session.",
                status_code=500,
            ) from exc

    @classmethod
    def get_session(cls, session_id: int) -> Optional[dict]:
        """Récupérer une session par son ID."""
        query = f"""
            SELECT id, candidate_id, status, current_question_index,
                   total_questions, created_at, updated_at
            FROM {cls.session_table}
            WHERE id = :id
        """
        try:
            with engine.connect() as conn:
                row = conn.execute(text(query), {"id": session_id}).mappings().first()
                return dict(row) if row is not None else None
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message="Erreur base de données lors de la récupération de la session.",
                status_code=500,
            ) from exc

    @classmethod
    def get_current_question(cls, session_id: int) -> Optional[dict]:
        """Récupérer la question courante d'une session."""
        session = cls.get_session(session_id)
        if not session or session["status"] != "in_progress":
            return None

        # Get all active questions ordered by id
        query = f"""
            SELECT id, text, category, type, score_weight, is_active
            FROM {cls.question_table}
            WHERE is_active = TRUE
            ORDER BY id
        """

        try:
            with engine.connect() as conn:
                questions = conn.execute(text(query)).mappings().all()

                if session["current_question_index"] >= len(questions):
                    return None

                current_question = questions[session["current_question_index"]]
                return dict(current_question)

        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message="Erreur base de données lors de la récupération de la question.",
                status_code=500,
            ) from exc

    @classmethod
    def submit_answer(cls, session_id: int, candidate_id: int, question_id: int, answer_text: str) -> dict:
        """Soumettre une réponse à une question."""
        # Validation: refuser les réponses vides ou composées uniquement d'espaces
        if not answer_text or not answer_text.strip():
            raise SmartCampusException(
                message="La réponse ne peut pas être vide.",
                status_code=400,
            )
        try:
            with engine.begin() as conn:
                # Lock and verify session.
                #
                # SQLite (used by the isolated unit tests) has no row-level
                # locking and rejects the ``FOR UPDATE`` clause outright,
                # while PostgreSQL (production) keeps the lock to serialize
                # concurrent submissions on the same session.
                lock_clause = (
                    "" if engine.dialect.name == "sqlite" else "FOR UPDATE"
                )
                session_query = f"""
                    SELECT id, candidate_id, status, current_question_index, total_questions
                    FROM {cls.session_table}
                    WHERE id = :id
                    {lock_clause}
                """
                session_result = conn.execute(text(session_query), {"id": session_id}).mappings().first()

                if not session_result:
                    raise SmartCampusException(
                        message="Session d'entretien introuvable.",
                        status_code=404,
                    )

                session = dict(session_result)

                if session["candidate_id"] != candidate_id:
                    raise SmartCampusException(
                        message="Accès refusé à cette session.",
                        status_code=403,
                    )

                if session["status"] != "in_progress":
                    raise SmartCampusException(
                        message="Cette session est terminée.",
                        status_code=400,
                    )

                # Get current question within transaction
                questions_query = f"""
                    SELECT id, text, category, type, score_weight, is_active
                    FROM {cls.question_table}
                    WHERE is_active = TRUE
                    ORDER BY id
                """
                questions = conn.execute(text(questions_query)).mappings().all()

                if session["current_question_index"] >= len(questions):
                    raise SmartCampusException(
                        message="Aucune question disponible pour cette session.",
                        status_code=400,
                    )

                current_question = dict(questions[session["current_question_index"]])
                if current_question["id"] != question_id:
                    raise SmartCampusException(
                        message="Question invalide pour cette session.",
                        status_code=400,
                    )

                # Check if already answered
                check_query = f"""
                    SELECT id FROM {cls.answer_table}
                    WHERE session_id = :session_id AND question_id = :question_id
                """
                existing = conn.execute(text(check_query), {
                    "session_id": session_id,
                    "question_id": question_id
                }).first()

                if existing:
                    raise SmartCampusException(
                        message="Cette question a déjà été répondue.",
                        status_code=400,
                    )

                # Insert answer
                answer_query = f"""
                    INSERT INTO {cls.answer_table}
                    (session_id, candidate_id, question_id, answer_text)
                    VALUES (:session_id, :candidate_id, :question_id, :answer_text)
                    RETURNING id, session_id, candidate_id, question_id, answer_text,
                              created_at, updated_at
                """

                answer_result = conn.execute(text(answer_query), {
                    "session_id": session_id,
                    "candidate_id": candidate_id,
                    "question_id": question_id,
                    "answer_text": answer_text
                }).mappings().first()

                if not answer_result:
                    raise SmartCampusException(
                        message="Impossible d'enregistrer la réponse.",
                        status_code=500,
                    )

                # Update session progress
                new_index = session["current_question_index"] + 1
                new_status = "completed" if new_index >= session["total_questions"] else "in_progress"

                update_query = f"""
                    UPDATE {cls.session_table}
                    SET current_question_index = :new_index,
                        status = :new_status,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = :session_id
                """

                conn.execute(text(update_query), {
                    "new_index": new_index,
                    "new_status": new_status,
                    "session_id": session_id
                })

                # Return result (transaction will commit automatically)
                next_question = None
                if new_index < len(questions):
                    next_question = dict(questions[new_index])
                return {
                    "answer": dict(answer_result),
                    "session": {
                        **session,
                        "current_question_index": new_index,
                        "status": new_status,
                        "current_question": next_question,
                    }
                }

        except IntegrityError as exc:
            raise SmartCampusException(
                message="Cette question a déjà été répondue (soumission concurrente détectée).",
                status_code=409,
            ) from exc
        except SmartCampusException:
            raise
        except SQLAlchemyError as exc:
            raise SmartCampusException(
                message="Erreur base de données lors de l'enregistrement de la réponse.",
                status_code=500,
            ) from exc

    @classmethod
    def get_session_with_current_question(cls, session_id: int, candidate_id: int) -> dict:
        """Récupérer une session avec sa question courante."""
        session = cls.get_session(session_id)
        if not session:
            raise SmartCampusException(
                message="Session d'entretien introuvable.",
                status_code=404,
            )

        if session["candidate_id"] != candidate_id:
            raise SmartCampusException(
                message="Accès refusé à cette session.",
                status_code=403,
            )

        current_question = None
        if session["status"] == "in_progress":
            current_question = cls.get_current_question(session_id)

        return {
            **session,
            "current_question": current_question
        }

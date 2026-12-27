"""Consultation par le candidat de ses propres entretiens et rapports (SA-81).

Sécurité : toutes les requêtes sont filtrées par ``candidate_id`` = utilisateur
authentifié. Une session qui n'appartient pas au candidat répond 404 (aucune
fuite d'existence). L'identité de l'évaluateur n'est jamais exposée.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dependencies import require_candidate
from app.db.models import (
    CompetencyReport,
    EvaluationCriterionScore,
    InterviewAnswer,
    InterviewEvaluation,
    InterviewSession,
    User,
)
from app.db.session import get_db
from app.schemas.interview_candidate_report import (
    CandidateCriterionScore,
    CandidateInterviewReport,
    CandidateInterviewSummary,
)

router = APIRouter(prefix="/api/interview/my", tags=["interview-candidate-report"])

_MESSAGES = {
    "in_progress": "Votre entretien n'est pas terminé. Le rapport sera disponible après son évaluation.",
    "awaiting_evaluation": (
        "Votre entretien est terminé. Il est en attente d'évaluation par l'établissement : "
        "votre rapport n'est pas encore disponible."
    ),
    "evaluated": "Votre rapport d'entretien est disponible.",
}


def _evaluation_status(session: InterviewSession, has_report: bool) -> str:
    if has_report:
        return "evaluated"
    return "awaiting_evaluation" if session.status == "completed" else "in_progress"


@router.get("/sessions", response_model=list[CandidateInterviewSummary])
def list_my_interviews(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    sessions = db.scalars(
        select(InterviewSession)
        .where(InterviewSession.candidate_id == current_user.id)
        .order_by(InterviewSession.created_at.desc(), InterviewSession.id.desc())
    ).all()
    reported = set(
        db.scalars(
            select(CompetencyReport.session_id)
            .join(
                InterviewEvaluation,
                InterviewEvaluation.id == CompetencyReport.evaluation_id,
            )
            .join(
                InterviewSession,
                InterviewSession.id == CompetencyReport.session_id,
            )
            .where(
                CompetencyReport.candidate_id == current_user.id,
                InterviewEvaluation.candidate_id == current_user.id,
                InterviewEvaluation.session_id == InterviewSession.id,
                InterviewSession.candidate_id == current_user.id,
            )
        ).all()
    )
    return [
        CandidateInterviewSummary(
            session_id=s.id,
            status=s.status,
            evaluation_status=_evaluation_status(s, s.id in reported),
            report_available=s.id in reported,
            total_questions=s.total_questions,
            started_at=s.created_at,
            completed_at=s.updated_at if s.status == "completed" else None,
        )
        for s in sessions
    ]


@router.get("/sessions/{session_id}/report", response_model=CandidateInterviewReport)
def get_my_interview_report(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    session = db.scalar(
        select(InterviewSession).where(
            InterviewSession.id == session_id,
            InterviewSession.candidate_id == current_user.id,
        )
    )
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entretien introuvable.")

    answered = db.scalar(
        select(func.count())
        .select_from(InterviewAnswer)
        .where(
            InterviewAnswer.session_id == session.id,
            InterviewAnswer.candidate_id == current_user.id,
        )
    ) or 0
    report = db.scalar(
        select(CompetencyReport).where(
            CompetencyReport.session_id == session.id,
            CompetencyReport.candidate_id == current_user.id,
        )
    )
    state = _evaluation_status(session, report is not None)
    base = dict(
        session_id=session.id,
        status=session.status,
        evaluation_status=state,
        report_available=report is not None,
        message=_MESSAGES[state],
        interview_date=session.created_at,
        completed_at=session.updated_at if session.status == "completed" else None,
        total_questions=session.total_questions,
        answered_questions=answered,
    )
    if report is None:
        return CandidateInterviewReport(**base)

    evaluation = db.get(InterviewEvaluation, report.evaluation_id)
    if (
        evaluation is None
        or evaluation.candidate_id != session.candidate_id
        or evaluation.session_id != session.id
    ):
        return CandidateInterviewReport(**{**base, "evaluation_status": "awaiting_evaluation",
                                           "report_available": False,
                                           "message": _MESSAGES["awaiting_evaluation"]})
    scores = db.scalars(
        select(EvaluationCriterionScore)
        .where(EvaluationCriterionScore.evaluation_id == evaluation.id)
        .order_by(EvaluationCriterionScore.id)
    ).all()
    return CandidateInterviewReport(
        **base,
        overall_score=report.overall_score,
        max_score=sum(s.max_score for s in scores) if scores else None,
        criteria=[
            CandidateCriterionScore(
                name=s.criterion_name, score=s.score, max_score=s.max_score, comment=s.comment
            )
            for s in scores
        ],
        strengths=evaluation.strengths,
        areas_for_improvement=evaluation.areas_for_improvement,
        comments=evaluation.comments,
        generated_at=report.generated_at,
    )

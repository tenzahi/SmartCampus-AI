"""Schémas de consultation par le candidat de son propre rapport d'entretien."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

EvaluationStatus = Literal["in_progress", "awaiting_evaluation", "evaluated"]


class CandidateInterviewSummary(BaseModel):
    session_id: int
    status: str
    evaluation_status: EvaluationStatus
    report_available: bool
    total_questions: int
    started_at: datetime
    completed_at: datetime | None = None


class CandidateCriterionScore(BaseModel):
    name: str
    score: float
    max_score: float
    comment: str | None = None


class CandidateInterviewReport(BaseModel):
    session_id: int
    status: str
    evaluation_status: EvaluationStatus
    report_available: bool
    message: str
    interview_date: datetime
    completed_at: datetime | None = None
    total_questions: int
    answered_questions: int
    overall_score: float | None = None
    max_score: float | None = None
    criteria: list[CandidateCriterionScore] = Field(default_factory=list)
    strengths: str | None = None
    areas_for_improvement: str | None = None
    comments: str | None = None
    generated_at: datetime | None = None

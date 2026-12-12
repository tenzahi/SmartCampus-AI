from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.evaluation_criteria import EvaluationCriteriaRead


class CriterionScoreInput(BaseModel):
    criterion_id: int = Field(..., gt=0, description="ID du critère évalué")
    score: float = Field(
        ...,
        ge=0,
        allow_inf_nan=False,
        description=(
            "Note attribuée au critère. La borne supérieure est le "
            "max_score du critère."
        ),
    )
    comment: Optional[str] = Field(
        None,
        max_length=5000,
        description="Commentaire optionnel pour ce critère",
    )


class InterviewEvaluationCreate(BaseModel):
    criterion_scores: List[CriterionScoreInput] = Field(
        ...,
        min_length=1,
        description="Note pour chaque critère actif",
    )
    strengths: Optional[str] = Field(
        None, max_length=5000, description="Points forts du candidat"
    )
    areas_for_improvement: Optional[str] = Field(
        None,
        max_length=5000,
        description="Axes d'amélioration du candidat",
    )
    comments: Optional[str] = Field(
        None, max_length=5000, description="Commentaire général de l'évaluateur"
    )

    @field_validator("criterion_scores")
    @classmethod
    def criterion_ids_must_be_unique(
        cls, value: List[CriterionScoreInput]
    ) -> List[CriterionScoreInput]:
        ids = [item.criterion_id for item in value]
        if len(ids) != len(set(ids)):
            raise ValueError("Un critère ne peut être noté qu'une seule fois.")
        return value


class CriterionScoreRead(BaseModel):
    id: int
    evaluation_id: int
    criterion_id: int
    criterion_name: str
    max_score: float
    score: float
    comment: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InterviewEvaluationRead(BaseModel):
    id: int
    session_id: int
    candidate_id: int
    candidate_email: str
    candidate_name: Optional[str] = None
    evaluator_id: int
    evaluator_email: str
    evaluator_name: Optional[str] = None
    overall_score: float
    strengths: Optional[str] = None
    areas_for_improvement: Optional[str] = None
    comments: Optional[str] = None
    report_id: Optional[int] = None
    criterion_scores: List[CriterionScoreRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InterviewEvaluationSummary(BaseModel):
    id: int
    session_id: int
    candidate_id: int
    candidate_email: str
    candidate_name: Optional[str] = None
    evaluator_id: int
    evaluator_email: str
    evaluator_name: Optional[str] = None
    overall_score: float
    report_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime


class PendingEvaluationRead(BaseModel):
    session_id: int
    candidate_id: int
    candidate_email: str
    candidate_name: Optional[str] = None
    status: str
    total_questions: int
    answer_count: int
    completed_at: datetime
    created_at: datetime


class EvaluationAnswerRead(BaseModel):
    answer_id: int
    question_id: int
    question_text: str
    question_category: Optional[str] = None
    question_type: Optional[str] = None
    question_score_weight: float
    answer_text: str
    submitted_at: datetime


class EvaluationWorkspaceRead(BaseModel):
    session_id: int
    candidate_id: int
    candidate_email: str
    candidate_name: Optional[str] = None
    status: str
    total_questions: int
    answer_count: int
    completed_at: datetime
    answers: List[EvaluationAnswerRead] = Field(default_factory=list)
    criteria: List[EvaluationCriteriaRead] = Field(default_factory=list)
    already_evaluated: bool = False
    evaluation_id: Optional[int] = None
    report_id: Optional[int] = None


class CompetencyReportRead(BaseModel):
    id: int
    evaluation_id: int
    session_id: int
    candidate_id: int
    candidate_email: str
    candidate_name: Optional[str] = None
    evaluator_id: int
    evaluator_email: str
    evaluator_name: Optional[str] = None
    overall_score: float
    criterion_scores: List[CriterionScoreRead] = Field(default_factory=list)
    strengths: Optional[str] = None
    areas_for_improvement: Optional[str] = None
    comments: Optional[str] = None
    generated_at: datetime
    created_at: datetime
    interview_completed_at: Optional[datetime] = None
    report_data: Optional[dict] = None

    model_config = ConfigDict(from_attributes=True)

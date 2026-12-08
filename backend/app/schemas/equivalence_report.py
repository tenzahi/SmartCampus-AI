from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from app.schemas.equivalence_comparison import EquivalenceComparisonRead


EquivalenceReportStatus = Literal["à examiner", "validé", "refusé"]
EquivalenceComparisonStatus = Literal[
    "compared",
    "no_candidate_courses",
    "insufficient_candidate_data",
    "insufficient_catalogue",
]
EquivalenceDecisionValue = Literal["validé", "refusé"]


class EquivalenceReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    programme_pedagogique_id: int = Field(..., ge=1)


class EquivalenceDecisionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: EquivalenceDecisionValue
    comment: str | None = Field(default=None, max_length=2000)

    @field_validator("comment")
    @classmethod
    def normalize_comment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class EquivalenceDecisionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reviewer_user_id: int | None
    reviewer_name: str
    previous_status: EquivalenceReportStatus
    decision: EquivalenceDecisionValue
    comment: str | None
    created_at: datetime


class EquivalenceReportSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    request_id: int
    programme_pedagogique_id: int
    programme_name: str
    academic_year: str | None
    comparison_status: EquivalenceComparisonStatus
    overall_score: float | None = Field(default=None, ge=0, le=100)
    status: EquivalenceReportStatus
    generated_at: datetime
    decision_by_user_id: int | None
    decision_at: datetime | None
    decision_comment: str | None


class EquivalenceReportRead(EquivalenceReportSummaryRead):
    comparison: EquivalenceComparisonRead = Field(
        validation_alias="comparison_data",
        serialization_alias="comparison",
    )
    decision_history: list[EquivalenceDecisionRead] = Field(
        default_factory=list,
        validation_alias="decisions",
        serialization_alias="decision_history",
    )

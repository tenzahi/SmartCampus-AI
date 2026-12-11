from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


ComparisonStatus = Literal[
    "matched",
    "partial",
    "missing",
    "insufficient_data",
]
ComparisonCriterionName = Literal[
    "content",
    "competencies",
    "credits",
    "hours",
]


class EquivalenceComparisonCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    programme_pedagogique_id: int = Field(..., ge=1)


class ComparisonCriterionRead(BaseModel):
    criterion: ComparisonCriterionName
    score: float | None = Field(default=None, ge=0, le=100)
    base_weight: float = Field(ge=0, le=1)
    effective_weight: float = Field(ge=0, le=1)
    explanation: str


class CourseComparisonRead(BaseModel):
    official_course_id: int
    official_course_code: str | None = None
    official_course_name: str
    official_credits: float | None = None
    official_hours: float | None = None
    candidate_course_id: int | None = None
    candidate_course_code: str | None = None
    candidate_course_name: str | None = None
    candidate_credits: float | None = None
    candidate_hours: float | None = None
    closest_candidate_course_id: int | None = None
    status: ComparisonStatus
    score: float | None = Field(default=None, ge=0, le=100)
    closest_candidate_score: float | None = Field(default=None, ge=0, le=100)
    closest_candidate_content_score: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )
    criteria: list[ComparisonCriterionRead]
    explanation: str


class UnmatchedCandidateCourseRead(BaseModel):
    candidate_course_id: int
    course_code: str | None = None
    course_name: str | None = None
    credits: float | None = None
    hours: float | None = None
    correction_status: str | None = None


class EquivalenceComparisonRead(BaseModel):
    request_id: int
    programme_pedagogique_id: int
    programme_name: str
    academic_year: str | None = None
    status: Literal[
        "compared",
        "no_candidate_courses",
        "insufficient_candidate_data",
        "insufficient_catalogue",
    ]
    overall_score: float | None = Field(default=None, ge=0, le=100)
    candidate_course_count: int = Field(ge=0)
    official_course_count: int = Field(ge=0)
    matched_count: int = Field(ge=0)
    partial_count: int = Field(ge=0)
    missing_count: int = Field(ge=0)
    comparisons: list[CourseComparisonRead]
    unmatched_candidate_courses: list[UnmatchedCandidateCourseRead]
    incomplete_candidate_courses: list[UnmatchedCandidateCourseRead] = Field(
        default_factory=list
    )
    criterion_weights: dict[ComparisonCriterionName, float]
    methodology: str
    warnings: list[str]
    decision_notice: str

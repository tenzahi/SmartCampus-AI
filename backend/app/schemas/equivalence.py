from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.equivalence_report import EquivalenceReportSummaryRead


class EquivalenceRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origin_institution: str = Field(..., min_length=1, max_length=200)
    origin_country: str = Field(..., min_length=1, max_length=100)
    origin_degree: str = Field(..., min_length=1, max_length=200)
    origin_level: str = Field(..., min_length=1, max_length=100)
    graduation_year: int | None = Field(default=None, ge=1900, le=32767)

    @field_validator(
        "origin_institution",
        "origin_country",
        "origin_degree",
        "origin_level",
    )
    @classmethod
    def non_vide_apres_normalisation(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Le champ ne peut pas être vide.")
        return value


class EquivalenceRequestRead(BaseModel):
    id: int
    origin_institution: str
    origin_country: str
    origin_degree: str
    origin_level: str
    graduation_year: int | None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EquivalenceReviewRequestSummaryRead(EquivalenceRequestRead):
    candidate_user_id: int
    candidate_name: str
    candidate_email: str
    report_count: int = 0


class EquivalenceReviewRequestRead(EquivalenceReviewRequestSummaryRead):
    documents: list["EquivalenceDocumentRead"] = Field(default_factory=list)
    courses: list["ExtractedCourseRead"] = Field(default_factory=list)
    reports: list[EquivalenceReportSummaryRead] = Field(default_factory=list)


class ExtractedCourseRead(BaseModel):
    id: int
    document_id: int
    course_name: str | None
    course_code: str | None
    credits: Decimal | None
    hours: Decimal | None
    grade: Decimal | None
    description: str | None = None
    competencies: list[str] = Field(default_factory=list)
    correction_status: str
    created_at: datetime
    updated_at: datetime


class ExtractedCourseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_name: str | None = Field(default=None, max_length=200)
    course_code: str | None = Field(default=None, max_length=50)
    credits: Decimal | None = Field(default=None, ge=0)
    hours: Decimal | None = Field(default=None, ge=0)
    grade: Decimal | None = Field(default=None, ge=0)
    description: str | None = None
    competencies: list[str] | None = None

    @field_validator("course_name")
    @classmethod
    def validate_course_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Le nom de la matière ne peut pas être vide.")
        return normalized

    @field_validator("course_code")
    @classmethod
    def validate_course_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()

    @field_validator("competencies")
    @classmethod
    def validate_competencies(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return [item.strip() for item in value if item.strip()]

    @model_validator(mode="after")
    def validate_non_empty_payload(self) -> "ExtractedCourseUpdate":
        if not self.model_fields_set:
            raise ValueError("Au moins un champ doit être fourni pour la mise à jour.")
        return self


class EquivalenceDocumentRead(BaseModel):
    id: int
    request_id: int
    document_type: Literal["transcript", "course_description"]
    original_filename: str
    size_bytes: int
    mime_type: str
    sha256: str
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExtractedCourseRead(BaseModel):
    id: int
    document_id: int
    course_name: str | None
    course_code: str | None
    credits: Decimal | None
    hours: Decimal | None
    grade: Decimal | None
    description: str | None = None
    competencies: list[str] = Field(default_factory=list)
    correction_status: str
    created_at: datetime
    updated_at: datetime


class ExtractedCourseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_name: str | None = Field(default=None, max_length=200)
    course_code: str | None = Field(default=None, max_length=50)
    credits: Decimal | None = Field(default=None, ge=0)
    hours: Decimal | None = Field(default=None, ge=0)
    grade: Decimal | None = Field(default=None, ge=0)
    description: str | None = None
    competencies: list[str] | None = None

    @field_validator("course_name")
    @classmethod
    def validate_course_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Le nom de la matière ne peut pas être vide.")
        return normalized

    @field_validator("course_code")
    @classmethod
    def validate_course_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()

    @field_validator("competencies")
    @classmethod
    def validate_competencies(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return [item.strip() for item in value if item.strip()]

    @model_validator(mode="after")
    def validate_non_empty_payload(self) -> "ExtractedCourseUpdate":
        if not self.model_fields_set:
            raise ValueError("Au moins un champ doit être fourni pour la mise à jour.")
        return self

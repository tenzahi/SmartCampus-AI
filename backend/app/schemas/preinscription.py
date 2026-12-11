from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


PreinscriptionStatus = Literal[
    "draft",
    "submitted",
    "under_review",
    "accepted",
    "rejected",
]
PreinscriptionDecisionValue = Literal["accepted", "rejected"]


class PreinscriptionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    programme_id: int = Field(..., ge=1)
    specialite_id: int | None = Field(default=None, ge=1)
    academic_year: str = Field(..., min_length=4, max_length=20)
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    nationality: str | None = Field(default=None, max_length=100)
    education_level: str | None = Field(default=None, max_length=100)
    origin_institution: str | None = Field(default=None, max_length=200)
    motivation: str | None = None

    @field_validator("academic_year")
    @classmethod
    def validate_academic_year(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("L'année académique ne peut pas être vide.")
        return normalized


class PreinscriptionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    programme_id: int | None = Field(default=None, ge=1)
    specialite_id: int | None = Field(default=None, ge=1)
    academic_year: str | None = Field(default=None, min_length=4, max_length=20)
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    nationality: str | None = Field(default=None, max_length=100)
    education_level: str | None = Field(default=None, max_length=100)
    origin_institution: str | None = Field(default=None, max_length=200)
    motivation: str | None = None

    @field_validator("academic_year")
    @classmethod
    def validate_academic_year(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("L'année académique ne peut pas être vide.")
        return normalized

    @model_validator(mode="after")
    def validate_non_empty_payload(self) -> "PreinscriptionUpdate":
        if not self.model_fields_set:
            raise ValueError("Au moins un champ doit être fourni pour la mise à jour.")
        return self


class PreinscriptionDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: PreinscriptionDecisionValue
    comment: str | None = Field(default=None, max_length=2000)

    @field_validator("comment")
    @classmethod
    def normalize_comment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class PreinscriptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    programme_id: int
    specialite_id: int | None
    academic_year: str
    first_name: str | None
    last_name: str | None
    email: str | None
    phone: str | None
    nationality: str | None
    education_level: str | None
    origin_institution: str | None
    motivation: str | None
    status: PreinscriptionStatus
    decision_comment: str | None
    reviewed_by_user_id: int | None
    submitted_at: datetime | None
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PreinscriptionFormationRead(BaseModel):
    id: int
    nom: str
    etablissement: str | None = None
    niveau: str | None = None


class PreinscriptionSpecialiteRead(BaseModel):
    id: int
    programme_id: int
    nom: str
    code: str


class PreinscriptionReviewDetailRead(PreinscriptionRead):
    formation: PreinscriptionFormationRead | None = None
    specialite: PreinscriptionSpecialiteRead | None = None
    documents_available: bool = False
    documents_unavailable_reason: str = (
        "Les documents ne sont pas disponibles dans le parcours de préinscription."
    )

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class InterviewAnswerCreate(BaseModel):
    question_id: int = Field(..., description="ID de la question à répondre")
    answer_text: str = Field(..., min_length=1, description="Réponse du candidat")

    @field_validator("answer_text")
    @classmethod
    def answer_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("La réponse ne peut pas être vide.")
        return value


class InterviewAnswerRead(BaseModel):
    id: int
    session_id: int
    candidate_id: int
    question_id: int
    answer_text: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

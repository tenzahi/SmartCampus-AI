from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class InterviewQuestionCreate(BaseModel):
    text: str = Field(..., description="Texte de la question")
    category: Optional[str] = Field(
        None, description="Catégorie optionnelle (ex: technique, comportementale)"
    )
    type: Optional[str] = Field(
        None, description="Type optionnel (ex: théorique, pratique)"
    )
    score_weight: float = Field(
        1.0, ge=0.1, le=10.0, description="Poids de la note (0.1 à 10)"
    )
    is_active: bool = Field(True, description="La question est active")


class InterviewQuestionUpdate(BaseModel):
    text: Optional[str] = Field(None, description="Texte de la question")
    category: Optional[str] = Field(
        None, description="Catégorie optionnelle"
    )
    type: Optional[str] = Field(None, description="Type optionnel")
    score_weight: Optional[float] = Field(
        None, ge=0.1, le=10.0, description="Poids de la note"
    )
    is_active: Optional[bool] = Field(
        None, description="État actif/inactif"
    )


class InterviewQuestionRead(BaseModel):
    id: int
    text: str
    category: Optional[str] = None
    type: Optional[str] = None
    score_weight: float
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
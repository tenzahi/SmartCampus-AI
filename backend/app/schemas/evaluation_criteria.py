from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class EvaluationCriteriaCreate(BaseModel):
    name: str = Field(..., description="Nom du critère d'évaluation")
    description: Optional[str] = Field(
        None, description="Description optionnelle du critère"
    )
    max_score: float = Field(
        ..., ge=0.1, le=100.0, description="Score maximum attribuable"
    )
    is_active: bool = Field(True, description="Le critère est actif")


class EvaluationCriteriaUpdate(BaseModel):
    name: Optional[str] = Field(None, description="Nom du critère")
    description: Optional[str] = Field(
        None, description="Description optionnelle"
    )
    max_score: Optional[float] = Field(
        None, ge=0.1, le=100.0, description="Score maximum"
    )
    is_active: Optional[bool] = Field(
        None, description="État actif/inactif"
    )


class EvaluationCriteriaRead(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    max_score: float
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
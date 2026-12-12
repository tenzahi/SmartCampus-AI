from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class InterviewSessionCreate(BaseModel):
    pass


class InterviewSessionRead(BaseModel):
    id: int
    candidate_id: int
    status: str
    current_question_index: int
    total_questions: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InterviewSessionWithQuestion(InterviewSessionRead):
    current_question: Optional[dict] = None
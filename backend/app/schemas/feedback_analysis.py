from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

AI_CATEGORY = Literal[
    "incorrect_information",
    "incomplete_answer",
    "irrelevant_answer",
    "unclear_or_unhelpful_tone",
    "missing_official_source",
    "other",
]
RUN_STATUS = Literal["pending", "running", "completed", "completed_with_errors", "failed"]
ITEM_STATUS = Literal["pending", "analyzed", "failed", "skipped"]


class FeedbackAnalysisRunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_feedbacks: int = Field(default=20, ge=1, le=50)
    force: bool = False


class PreparedContextMessage(BaseModel):
    role: str
    content: str


class PreparedFeedbackItem(BaseModel):
    feedback_id: int
    message_id: int
    conversation_id: str
    feedback_user_id: int
    reason_code: str | None = None
    candidate_comment: str | None = None
    assistant_message: str
    conversation_context: list[PreparedContextMessage] = Field(default_factory=list)
    source_feedback_updated_at: datetime
    source_content_hash: str


class LLMFeedbackAnalysisItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feedback_id: int
    category: AI_CATEGORY
    problem_summary: str = Field(min_length=1, max_length=500)
    improvement_suggestion: str = Field(min_length=1, max_length=500)

    @field_validator("problem_summary", "improvement_suggestion")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value cannot be empty")
        return cleaned


class LLMRecurringProblem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: AI_CATEGORY
    count: int = Field(ge=1)
    summary: str = Field(min_length=1, max_length=500)
    recommended_action: str = Field(min_length=1, max_length=500)

    @field_validator("summary", "recommended_action")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value cannot be empty")
        return cleaned


class LLMFeedbackAnalysisResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[LLMFeedbackAnalysisItem]
    # Champs globaux : optionnels et ignorés par le pipeline FB-02 — la synthèse
    # globale persistée est produite séparément (synthèse LLM finale ou repli
    # déterministe). Ils restent déclarés pour tolérer un modèle qui les renvoie.
    global_summary: str = Field(default="", max_length=1000)
    global_recommendations: list[str] = Field(default_factory=list)
    recurring_problems: list[LLMRecurringProblem] = Field(default_factory=list)

    @field_validator("global_summary")
    @classmethod
    def _strip_summary(cls, value: str) -> str:
        # Optionnel : un résumé global vide est toléré (non utilisé par l'appelant).
        return value.strip()

    @field_validator("global_recommendations")
    @classmethod
    def _clean_recommendations(cls, value: list[str]) -> list[str]:
        cleaned = [v.strip() for v in value if v and v.strip()]
        return cleaned[:10]

    @model_validator(mode="after")
    def _dedupe_items(self) -> "LLMFeedbackAnalysisResponse":
        seen: set[int] = set()
        deduped: list[LLMFeedbackAnalysisItem] = []
        for item in self.items:
            if item.feedback_id in seen:
                continue
            seen.add(item.feedback_id)
            deduped.append(item)
        self.items = deduped
        return self


class FeedbackAnalysisItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    source_feedback_id: int
    source_message_id: int
    source_conversation_id: str
    status: ITEM_STATUS
    reason_code: str | None = None
    candidate_comment: str | None = None
    assistant_message_content: str | None = None
    context_messages_json: list[dict] | None = None
    ai_category: AI_CATEGORY | None = None
    problem_summary: str | None = None
    improvement_suggestion: str | None = None
    error_message: str | None = None
    source_feedback_updated_at: datetime
    analyzed_at: datetime | None = None
    created_at: datetime


class FeedbackAnalysisRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: RUN_STATUS
    triggered_by_user_id: int | None = None
    model_name: str
    prompt_version: str
    input_feedback_count: int
    analyzed_count: int
    failed_count: int
    skipped_count: int
    global_summary: str | None = None
    global_recommendations_json: list[str] | None = None
    recurring_problems_json: list[dict] | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class FeedbackAnalysisRunDetail(FeedbackAnalysisRunRead):
    items: list[FeedbackAnalysisItemRead] = Field(default_factory=list)


class FeedbackAnalysisRunListResponse(BaseModel):
    items: list[FeedbackAnalysisRunRead]
    total: int

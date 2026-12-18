from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


FeedbackRating = Literal["useful", "not_useful"]
FeedbackReasonCode = Literal["incorrect", "incomplete", "irrelevant"]


class FeedbackAnalyticsSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total: int
    useful: int
    not_useful: int
    reasons: dict[FeedbackReasonCode, int]


class FeedbackAnalyticsTrendPoint(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: date
    total: int
    useful: int
    not_useful: int


class FeedbackAnalyticsTrendResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trend: list[FeedbackAnalyticsTrendPoint]


class FeedbackAnalyticsReasonsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    reasons: dict[FeedbackReasonCode, int]
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


FeedbackRating = Literal["useful", "not_useful"]
FeedbackReasonCode = Literal["incorrect", "incomplete", "irrelevant"]


class MessageFeedbackUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: FeedbackRating
    reason_code: FeedbackReasonCode | None = None
    comment: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_negative_feedback_fields(self) -> "MessageFeedbackUpsert":
        if self.comment is not None:
            self.comment = self.comment.strip()
            if self.comment == "":
                self.comment = None

        if self.rating == "useful":
            # Regle metier: passer a utile supprime motif/commentaire.
            self.reason_code = None
            self.comment = None
            return self

        # rating == not_useful
        if self.reason_code is None:
            raise ValueError("Le motif est obligatoire pour une evaluation negative.")
        return self


class MessageFeedbackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    message_id: int
    user_id: int
    rating: FeedbackRating
    reason_code: FeedbackReasonCode | None = None
    comment: str | None = None
    created_at: datetime
    updated_at: datetime

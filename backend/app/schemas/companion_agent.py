from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


from app.schemas.appointment import AppointmentRead, AppointmentSlotRead


CompanionState = Literal[
    "collecting",
    "awaiting_confirmation",
    "submitted",
    "appointment_selecting",
    "appointment_awaiting_confirmation",
    "appointment_booked",
    "appointment_unavailable",
    "appointment_cancelled",
]


class CompanionChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID | None = None
    message: str | None = Field(default=None, min_length=1, max_length=2000)
    programme_id: int | None = Field(default=None, ge=1)
    academic_year: str | None = Field(default=None, min_length=4, max_length=20)
    updates: dict[str, Any] | None = None
    confirm: bool = False
    confirmation_token: str | None = Field(default=None, min_length=1, max_length=200)
    list_slots: bool = False
    selected_slot_id: int | None = Field(default=None, ge=1)
    appointment_notes: str | None = Field(default=None, max_length=2000)
    cancel_appointment: bool = False

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Le message ne peut pas être vide.")
        return normalized

    @field_validator("academic_year")
    @classmethod
    def validate_academic_year(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("L'année académique ne peut pas être vide.")
        return normalized


class CompanionChatResponse(BaseModel):
    conversation_id: UUID
    state: CompanionState
    reply: str
    collected_data: dict[str, Any]
    missing_fields: list[str]
    summary: dict[str, Any] | None = None
    confirmation_token: str | None = None
    preinscription_id: int | None = None
    available_slots: list[AppointmentSlotRead] = Field(default_factory=list)
    selected_slot: AppointmentSlotRead | None = None
    appointment_id: int | None = None
    appointment: AppointmentRead | None = None
    programme_name: str | None = None
    programme_candidates: list[dict[str, Any]] = Field(default_factory=list)


class CompanionResumeMessage(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    created_at: datetime


class CompanionResumeResponse(BaseModel):
    conversation_id: UUID
    state: CompanionState
    messages: list[CompanionResumeMessage]
    collected_data: dict[str, Any]
    missing_fields: list[str]
    summary: dict[str, Any] | None = None
    confirmation_token: str | None = None
    preinscription_id: int | None = None
    available_slots: list[AppointmentSlotRead] = Field(default_factory=list)
    selected_slot: AppointmentSlotRead | None = None
    appointment_id: int | None = None
    appointment: AppointmentRead | None = None
    programme_name: str | None = None
    programme_candidates: list[dict[str, Any]] = Field(default_factory=list)

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


AppointmentStatus = Literal["pending", "confirmed", "cancelled"]


class AppointmentSlotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    starts_at: datetime
    ends_at: datetime
    location: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def validate_time_range(self) -> "AppointmentSlotCreate":
        if self.ends_at <= self.starts_at:
            raise ValueError("La date de fin doit être postérieure à la date de début.")
        return self


class AppointmentSlotUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    starts_at: datetime | None = None
    ends_at: datetime | None = None
    location: str | None = Field(default=None, max_length=200)
    is_available: bool | None = None

    @model_validator(mode="after")
    def validate_time_range(self) -> "AppointmentSlotUpdate":
        if self.starts_at is not None and self.ends_at is not None:
            if self.ends_at <= self.starts_at:
                raise ValueError("La date de fin doit être postérieure à la date de début.")
        if not self.model_fields_set:
            raise ValueError("Au moins un champ doit être fourni.")
        return self


class AppointmentSlotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    responsable_user_id: int
    starts_at: datetime
    ends_at: datetime
    location: str | None
    is_available: bool
    created_at: datetime
    updated_at: datetime


class AppointmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slot_id: int = Field(..., ge=1)
    notes: str | None = Field(default=None, max_length=2000)


class AppointmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slot_id: int
    candidate_user_id: int
    status: AppointmentStatus
    notes: str | None
    cancelled_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ResponsableAppointmentRead(AppointmentRead):
    starts_at: datetime
    ends_at: datetime
    location: str | None
    candidate_name: str
    candidate_email: str


class CandidateAppointmentRead(AppointmentRead):
    starts_at: datetime
    ends_at: datetime
    location: str | None


from datetime import datetime, timezone
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

class ExposureIn(BaseModel):
    """Request contract for a social-platform exposure event."""

    model_config = ConfigDict(extra="forbid")

    external_event_id: str = Field(min_length=1, max_length=160)
    user_id: str = Field(min_length=1, max_length=64)
    content_id: str = Field(min_length=1, max_length=160)

    platform: str = Field(min_length=1, max_length=40)
    content: str = Field(min_length=1, max_length=30000)

    content_type: str = Field(default="text", min_length=1, max_length=40)
    language: str | None = Field(default=None, max_length=16)

    occurred_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    event_type: str = Field(default="impression", min_length=1, max_length=40)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ExposureAccepted(BaseModel):
    """Response returned after accepting an exposure event."""

    event_id: str
    job_id: str
    status: str = "accepted"
    duplicate: bool = False



class ProfilePatch(BaseModel):
    """Fields that can be updated through the profile PATCH endpoint."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr | None = None
    display_name: str | None = Field(default=None, max_length=160)

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()

        if not value:
            raise ValueError("Display name cannot be empty")

        return value

    @model_validator(mode="after")
    def require_at_least_one_field(self):
        if not self.model_fields_set:
            raise ValueError("At least one profile field must be provided")

        return self


class PreferencesIn(BaseModel):
    """User notification and reporting preferences."""

    model_config = ConfigDict(extra="forbid")

    email_enabled: bool = False
    threshold_alerts_enabled: bool = True

    report_frequency: str = Field(
        default="weekly",
        pattern="^(daily|weekly|monthly|off)$",
    )

    threshold: float = Field(default=0.60, ge=0.0, le=1.0)


class InternalContextEvent(BaseModel):
    """One exposure event with its latest available evaluation."""

    model_config = ConfigDict(extra="forbid")

    event_id: str
    content_id: str
    event_type: str
    occurred_at: datetime

    evaluation_result: str
    misinformation_score: float
    disturbing_score: float
    fear_anxiety_score: float


class InternalContext(BaseModel):
    """Response containing a user's exposure history."""

    model_config = ConfigDict(extra="forbid")

    user_id: str
    window_days: int
    events: list[InternalContextEvent] = Field(default_factory=list)
    
    

class JobStatusResponse(BaseModel):
    """Response containing workflow job status."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    status: str
    stage: str
    error: str | None = None
    updated_at: datetime


class ProfileNotifications(BaseModel):
    """Notification settings included in a user profile."""

    model_config = ConfigDict(extra="forbid")

    email_enabled: bool
    threshold_alerts_enabled: bool
    report_frequency: str
    threshold: float


class ProfileResponse(BaseModel):
    """User profile response."""

    model_config = ConfigDict(extra="forbid")

    user_id: str
    email: EmailStr | None = None
    display_name: str | None = None
    preferences: dict[str, Any] = Field(default_factory=dict)
    intelligence: dict[str, Any] | None = None
    notifications: ProfileNotifications | None = None


class ProfileUpdatedResponse(BaseModel):
    """Confirmation after a profile update."""

    model_config = ConfigDict(extra="forbid")

    status: str
    user_id: str


class PreferencesUpdatedResponse(BaseModel):
    """Confirmation and saved notification preferences."""

    model_config = ConfigDict(extra="forbid")

    status: str
    preferences: PreferencesIn
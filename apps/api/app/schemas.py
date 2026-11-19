
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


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


class InternalContext(BaseModel):
    """Context returned for internal intelligence processing."""

    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=64)
    window_days: int = Field(ge=1, le=365)
    events: list[dict[str, Any]] = Field(default_factory=list)

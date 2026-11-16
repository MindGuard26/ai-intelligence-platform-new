from datetime import datetime, timezone
from pydantic import BaseModel, Field, EmailStr, ConfigDict
class ExposureIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external_event_id: str = Field(min_length=1, max_length=160)
    user_id: str = Field(min_length=1, max_length=64)
    content_id: str = Field(min_length=1, max_length=160)
    platform: str = Field(min_length=1, max_length=40)
    content: str = Field(min_length=1, max_length=30000)
    content_type: str = "text"
    language: str | None = None
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    event_type: str = "impression"
    metadata: dict = Field(default_factory=dict)
class ExposureAccepted(BaseModel):
    event_id: str
    job_id: str
    status: str = "accepted"
    duplicate: bool = False
class ProfilePatch(BaseModel):
    email: EmailStr | None = None
    display_name: str | None = None
class PreferencesIn(BaseModel):
    email_enabled: bool = False
    threshold_alerts_enabled: bool = True
    report_frequency: str = Field(default="weekly", pattern="^(daily|weekly|monthly|off)$")
    threshold: float = Field(default=.60, ge=0, le=1)
class InternalContext(BaseModel):
    user_id: str
    window_days: int
    events: list[dict]

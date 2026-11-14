from pydantic import BaseModel, ConfigDict, Field

from app.schemas.content import ContentEvaluationOutput


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Agent2Handoff(StrictModel):
    event_id: str
    user_id: str

    content_id: str

    evaluation: ContentEvaluationOutput

    reason: str

    created_at: str

    schema_version: str = "1.0.0"
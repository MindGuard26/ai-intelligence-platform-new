from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.app.core.config import settings
from apps.api.app.db import engine, get_session , SessionLocal
from apps.api.app.models import (
    Base, ContentEvaluation, ContentItem, ExposureEvent, NotificationPreference,
    OutboxEvent, User, UserIntelligence, UserProfile, WorkflowJob,
)
from apps.api.app.schemas import (
    ExposureAccepted,
    ExposureIn,
    InternalContext,
    JobStatusResponse,
    PreferencesIn,
    PreferencesUpdatedResponse,
    ProfilePatch,
    ProfileResponse,
    ProfileUpdatedResponse,
)

from apps.api.app.security import require_internal_token, require_social_key

from sqlalchemy.dialects.postgresql import insert as pg_insert

from redis.asyncio import Redis
from sqlalchemy import text

app = FastAPI(title=settings.app_name, version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in settings.cors_origins.split(",") if x.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)


@app.on_event("startup")
async def startup():
    # Schema creation is deliberately disabled here. Use Alembic for all environments.
    return None


@app.on_event("shutdown")
async def shutdown():
    await engine.dispose()


@app.get("/health")
async def health():
    return {"status": "ok", "service": "platform-api"}


@app.get("/ready")
async def readiness():
    checks = {}

    # Check PostgreSQL
    try:
        async with SessionLocal() as db:
            await db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "unavailable"

    # Check Valkey
    redis_client = Redis.from_url(settings.valkey_url)

    try:
        await redis_client.ping()
        checks["valkey"] = "ok"
    except Exception:
        checks["valkey"] = "unavailable"
    finally:
        await redis_client.aclose()

    is_ready = all(
        value == "ok"
        for value in checks.values()
    )

    if not is_ready:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "not_ready",
                "checks": checks,
            },
        )

    return {
        "status": "ready",
        "checks": checks,
    }

@app.post(settings.api_prefix + "/events/exposure", response_model=ExposureAccepted, status_code=202)
async def ingest_exposure(
    payload: ExposureIn,
    source: str = Depends(require_social_key),
    db: AsyncSession = Depends(get_session),
):
    # UniqueConstraint(source, external_event_id) is the final concurrency-safe guard.
    existing = await db.scalar(
        select(ExposureEvent).where(
            ExposureEvent.source == source,
            ExposureEvent.external_event_id == payload.external_event_id,
        )
    )
    if existing:
        job = await db.scalar(select(WorkflowJob).where(WorkflowJob.event_id == existing.id))
        return ExposureAccepted(
            event_id=existing.id,
            job_id=job.id if job else "",
            duplicate=True,
        )

    try:
        # Ensure the user exists. Concurrent requests are safe.
        await db.execute(
            pg_insert(User)
            .values(id=payload.user_id)
            .on_conflict_do_nothing(
                index_elements=[User.id]
            )
        )

        # Ensure the profile exists, including for older users.
        await db.execute(
            pg_insert(UserProfile)
            .values(user_id=payload.user_id)
            .on_conflict_do_nothing(
                index_elements=[UserProfile.user_id]
            )
        )

        # Ensure notification preferences exist.
        await db.execute(
            pg_insert(NotificationPreference)
            .values(user_id=payload.user_id)
            .on_conflict_do_nothing(
                index_elements=[NotificationPreference.user_id]
            )
        )

        content_hash = hashlib.sha256(payload.content.encode("utf-8")).hexdigest()
        content = await db.get(ContentItem, payload.content_id)
        if content and content.content_hash != content_hash:
            raise HTTPException(
                status_code=409,
                detail="content_id already exists with different content; use a versioned content_id",
            )
        if content is None:
            db.add(ContentItem(
                id=payload.content_id,
                platform=payload.platform,
                content_type=payload.content_type,
                content=payload.content,
                content_hash=content_hash,
                language=payload.language,
                metadata_json=payload.metadata,
            ))

        event_id, job_id = str(uuid4()), str(uuid4())
        db.add(ExposureEvent(
            id=event_id,
            user_id=payload.user_id,
            content_id=payload.content_id,
            source=source,
            external_event_id=payload.external_event_id,
            occurred_at=payload.occurred_at,
            event_type=payload.event_type,
            metadata_json=payload.metadata,
        ))
        db.add(WorkflowJob(id=job_id, event_id=event_id, status="queued", stage="agent1"))
        db.add(OutboxEvent(
            topic="process_exposure",
            payload={"event_id": event_id, "job_id": job_id},
            status="pending",
        ))
        await db.commit()
        return ExposureAccepted(event_id=event_id, job_id=job_id)
    except IntegrityError:
        await db.rollback()
        existing = await db.scalar(
            select(ExposureEvent).where(
                ExposureEvent.source == source,
                ExposureEvent.external_event_id == payload.external_event_id,
            )
        )
        if existing:
            job = await db.scalar(select(WorkflowJob).where(WorkflowJob.event_id == existing.id))
            return ExposureAccepted(event_id=existing.id, job_id=job.id if job else "", duplicate=True)
        raise HTTPException(status_code=409, detail="Conflicting event or content identifier")



@app.get(
    settings.api_prefix + "/jobs/{job_id}",
    response_model=JobStatusResponse,
)
async def get_job(
    job_id: str,
    source: str = Depends(require_social_key),
    db: AsyncSession = Depends(get_session),
):
    """
    Return a workflow job only if it belongs to the
    authenticated social integration.
    """

    job = await db.scalar(
        select(WorkflowJob)
        .join(
            ExposureEvent,
            WorkflowJob.event_id == ExposureEvent.id,
        )
        .where(
            WorkflowJob.id == job_id,
            ExposureEvent.source == source,
        )
    )

    # Return the same response for missing and unauthorized jobs.
    if job is None:
        raise HTTPException(
            status_code=404,
            detail="Job not found",
        )

    return {
        "job_id": job.id,
        "status": job.status,
        "stage": job.stage,
        "error": job.error,
        "updated_at": job.updated_at,
    }


@app.get(
    settings.api_prefix + "/users/{user_id}/profile",
    response_model=ProfileResponse,
)
async def get_profile(
    user_id: str,
    _=Depends(require_social_key),
    db: AsyncSession = Depends(get_session),
):
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    profile = await db.get(UserProfile, user_id)
    pref = await db.get(NotificationPreference, user_id)
    return {
        "user_id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "preferences": profile.preferences if profile else {},
        "intelligence": profile.latest_intelligence if profile else None,
        "notifications": None if pref is None else {
            "email_enabled": pref.email_enabled,
            "threshold_alerts_enabled": pref.threshold_alerts_enabled,
            "report_frequency": pref.report_frequency,
            "threshold": pref.threshold,
        },
    }




@app.patch(
    settings.api_prefix + "/users/{user_id}/profile",
    response_model=ProfileUpdatedResponse,
)
async def update_profile(
    user_id: str,
    payload: ProfilePatch,
    _=Depends(require_social_key),
    db: AsyncSession = Depends(get_session),
):
    user = await db.get(User, user_id)

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="User not found",
        )

    updates = payload.model_dump(exclude_unset=True)

    for key, value in updates.items():
        setattr(user, key, value)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Profile update conflicts with existing data",
        ) from exc

    return {
        "status": "updated",
        "user_id": user_id,
    }

@app.put(
    settings.api_prefix + "/users/{user_id}/notification-preferences",
    response_model=PreferencesUpdatedResponse,
)
async def update_preferences(
    user_id: str,
    payload: PreferencesIn,
    _=Depends(require_social_key),
    db: AsyncSession = Depends(get_session),
):
    if not await db.get(User, user_id):
        raise HTTPException(404, "User not found")
    pref = await db.get(NotificationPreference, user_id)
    if pref is None:
        pref = NotificationPreference(user_id=user_id)
        db.add(pref)
    for key, value in payload.model_dump().items():
        setattr(pref, key, value)
    if not payload.email_enabled or payload.report_frequency == "off":
        pref.next_report_at = None
    else:
        interval = {
            "daily": timedelta(days=1),
            "weekly": timedelta(days=7),
            "monthly": timedelta(days=30),
        }[payload.report_frequency]
        pref.next_report_at = datetime.now(timezone.utc) + interval
    await db.commit()
    return {"status": "updated", "preferences": payload.model_dump()}


@app.get(settings.api_prefix + "/users/{user_id}/intelligence")
async def get_intelligence(
    user_id: str,
    _=Depends(require_social_key),
    db: AsyncSession = Depends(get_session),
):
    row = await db.scalar(
        select(UserIntelligence)
        .where(UserIntelligence.user_id == user_id)
        .order_by(UserIntelligence.generated_at.desc())
        .limit(1)
    )
    if row is None:
        raise HTTPException(404, "No intelligence report available")
    return row.payload


@app.get(
    "/internal/v1/users/{user_id}/context",
    response_model=InternalContext,
)
async def internal_user_context(
    user_id: str,
    window_days: int = Query(default=30, ge=1, le=365),
    _=Depends(require_internal_token),
    db: AsyncSession = Depends(get_session),
):
    cutoff = datetime.now(timezone.utc) - timedelta(days=window_days)
    latest_evaluation_id = (
        select(ContentEvaluation.id)
        .where(
            ContentEvaluation.content_id == ExposureEvent.content_id
        )
        .order_by(
            ContentEvaluation.created_at.desc(),
            ContentEvaluation.id.desc(),
        )
        .limit(1)
        .correlate(ExposureEvent)
        .scalar_subquery()
    )

    rows = (
        await db.execute(
            select(ExposureEvent, ContentEvaluation)
            .outerjoin(
                ContentEvaluation,
                ContentEvaluation.id == latest_evaluation_id,
            )
            .where(
                ExposureEvent.user_id == user_id,
                ExposureEvent.occurred_at >= cutoff,
                ExposureEvent.occurred_at <= datetime.now(timezone.utc),
            )
            .order_by(ExposureEvent.occurred_at.asc())
        )
    ).all()
    events = []
    for event, evaluation in rows:
        payload = evaluation.payload if evaluation else {}
        events.append({
            "event_id": event.id,
            "content_id": event.content_id,
            "event_type": event.event_type,
            "occurred_at": event.occurred_at.isoformat(),
            "evaluation_result": payload.get("result", "INCONCLUSIVE"),
            "misinformation_score": payload.get("misinformation", {}).get("score", 0),
            "disturbing_score": payload.get("disturbing_content", {}).get("score", 0),
            "fear_anxiety_score": payload.get("fear_anxiety", {}).get("score", 0),
        })
    return {"user_id": user_id, "window_days": window_days, "events": events}

from __future__ import annotations
import hashlib, json
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.db import get_session, engine
from app.models import Base, User, UserProfile, ContentItem, ExposureEvent, WorkflowJob, OutboxEvent, NotificationPreference, UserIntelligence
from app.schemas import ExposureIn, ExposureAccepted, ProfilePatch, PreferencesIn
from app.security import require_social_key, require_internal_token

app = FastAPI(title=settings.app_name, version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in settings.cors_origins.split(",")], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

@app.on_event("startup")
async def startup():
    # Development convenience only. Production uses Alembic migrations.
    if settings.environment == "development":
        async with engine.begin() as conn: await conn.run_sync(Base.metadata.create_all)

@app.get("/health")
async def health(): return {"status":"ok", "service":"platform-api"}

@app.post(settings.api_prefix + "/events/exposure", response_model=ExposureAccepted, status_code=202)
async def ingest_exposure(payload: ExposureIn, source: str = Depends(require_social_key), db: AsyncSession = Depends(get_session)):
    existing = await db.scalar(select(ExposureEvent).where(ExposureEvent.source == source, ExposureEvent.external_event_id == payload.external_event_id))
    if existing:
        job = await db.scalar(select(WorkflowJob).where(WorkflowJob.event_id == existing.id))
        return ExposureAccepted(event_id=existing.id, job_id=job.id if job else "", duplicate=True)
    user = await db.get(User, payload.user_id)
    if not user:
        user = User(id=payload.user_id); db.add(user); db.add(UserProfile(user_id=payload.user_id)); db.add(NotificationPreference(user_id=payload.user_id))
    content_hash = hashlib.sha256(payload.content.encode("utf-8")).hexdigest()
    content = await db.get(ContentItem, payload.content_id)
    if content and content.content_hash != content_hash:
        # Content IDs are immutable versions. Reject accidental mutation under the same ID.
        raise HTTPException(409, "content_id already exists with different content; use a versioned content_id")
    if not content:
        content = ContentItem(id=payload.content_id, platform=payload.platform, content_type=payload.content_type, content=payload.content, content_hash=content_hash, language=payload.language, metadata_json=payload.metadata)
        db.add(content)
    event_id = str(uuid4())
    event = ExposureEvent(id=event_id, user_id=payload.user_id, content_id=payload.content_id, source=source, external_event_id=payload.external_event_id, occurred_at=payload.occurred_at, event_type=payload.event_type, metadata_json=payload.metadata)
    db.add(event)
    job_id = str(uuid4())
    db.add(WorkflowJob(id=job_id, event_id=event.id, status="queued", stage="agent1"))
    db.add(OutboxEvent(topic="process_exposure", payload={"event_id": event.id, "job_id": job_id}))
    await db.commit()
    return ExposureAccepted(event_id=event.id, job_id=job_id)

@app.get(settings.api_prefix + "/jobs/{job_id}")
async def get_job(job_id: str, _=Depends(require_social_key), db: AsyncSession=Depends(get_session)):
    job = await db.get(WorkflowJob, job_id)
    if not job: raise HTTPException(404, "Job not found")
    return {"job_id":job.id,"status":job.status,"stage":job.stage,"error":job.error,"updated_at":job.updated_at}

@app.get(settings.api_prefix + "/users/{user_id}/profile")
async def get_profile(user_id: str, _=Depends(require_social_key), db: AsyncSession=Depends(get_session)):
    user=await db.get(User,user_id)
    if not user: raise HTTPException(404,"User not found")
    profile=await db.get(UserProfile,user_id); pref=await db.get(NotificationPreference,user_id)
    return {"user_id":user.id,"email":user.email,"display_name":user.display_name,"preferences":profile.preferences if profile else {},"intelligence":profile.latest_intelligence if profile else None,"notifications":({"email_enabled":pref.email_enabled,"threshold_alerts_enabled":pref.threshold_alerts_enabled,"report_frequency":pref.report_frequency,"threshold":pref.threshold} if pref else None)}

@app.patch(settings.api_prefix + "/users/{user_id}/profile")
async def update_profile(user_id: str, payload: ProfilePatch, _=Depends(require_social_key), db: AsyncSession=Depends(get_session)):
    user=await db.get(User,user_id)
    if not user: raise HTTPException(404,"User not found")
    for k,v in payload.model_dump(exclude_unset=True).items(): setattr(user,k,v)
    await db.commit(); return {"status":"updated","user_id":user_id}

@app.put(settings.api_prefix + "/users/{user_id}/notification-preferences")
async def update_preferences(user_id: str, payload: PreferencesIn, _=Depends(require_social_key), db: AsyncSession=Depends(get_session)):
    if not await db.get(User,user_id): raise HTTPException(404,"User not found")
    pref=await db.get(NotificationPreference,user_id)
    if not pref: pref=NotificationPreference(user_id=user_id); db.add(pref)
    for k,v in payload.model_dump().items(): setattr(pref,k,v)
    if payload.report_frequency == "off" or not payload.email_enabled:
        pref.next_report_at = None
    else:
        from datetime import timedelta
        delta = {"daily": timedelta(days=1), "weekly": timedelta(days=7), "monthly": timedelta(days=30)}[payload.report_frequency]
        pref.next_report_at = datetime.now(timezone.utc) + delta
    await db.commit(); return {"status":"updated","preferences":payload.model_dump()}

@app.get(settings.api_prefix + "/users/{user_id}/intelligence")
async def get_intelligence(user_id: str, _=Depends(require_social_key), db: AsyncSession=Depends(get_session)):
    row=await db.scalar(select(UserIntelligence).where(UserIntelligence.user_id==user_id).order_by(UserIntelligence.generated_at.desc()).limit(1))
    if not row: raise HTTPException(404,"No intelligence report available")
    return row.payload

@app.get("/internal/v1/users/{user_id}/context", dependencies=[Depends(require_internal_token)])
async def internal_user_context(user_id: str, window_days: int=30, db: AsyncSession=Depends(get_session)):
    from datetime import timedelta
    cutoff=datetime.now(timezone.utc)-timedelta(days=window_days)
    rows=(await db.execute(select(ExposureEvent, ContentEvaluation).join(ContentItem, ContentItem.id==ExposureEvent.content_id).outerjoin(ContentEvaluation, ContentEvaluation.content_id==ExposureEvent.content_id).where(ExposureEvent.user_id==user_id, ExposureEvent.occurred_at>=cutoff))).all()
    events=[]
    for ev, evaluation in rows:
        p=evaluation.payload if evaluation else {}
        events.append({"occurred_at":ev.occurred_at.isoformat(),"evaluation_result":p.get("result","INCONCLUSIVE"),"misinformation_score":p.get("misinformation",{}).get("score",0),"disturbing_score":p.get("disturbing_content",{}).get("score",0),"fear_anxiety_score":p.get("fear_anxiety",{}).get("score",0)})
    return {"user_id":user_id,"window_days":window_days,"events":events}

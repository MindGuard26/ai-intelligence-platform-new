from __future__ import annotations
import asyncio, smtplib, os
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
import httpx
from redis import Redis
from rq import Queue, Worker
from rq import Retry
from rq.exceptions import DuplicateJobError
from sqlalchemy import select
from app.core.config import settings
from app.db import SessionLocal
from app.models import ExposureEvent, ContentItem, ContentEvaluation, User, UserProfile, UserIntelligence, WorkflowJob, NotificationPreference, NotificationDelivery, OutboxEvent
from intelligence import Agent2, ExposureEvent as Agent2Event

redis_conn=Redis.from_url(settings.valkey_url)

async def _process_exposure_async(event_id: str, job_id: str):
    async with SessionLocal() as db:
        event=await db.get(ExposureEvent,event_id)
        job=await db.get(WorkflowJob,job_id)
        if not event or not job: return
        content=await db.get(ContentItem,event.content_id)
        job.status="processing"; job.stage="agent1"; await db.commit()
        try:
            existing = await db.scalar(select(ContentEvaluation).where(ContentEvaluation.content_id == content.id).order_by(ContentEvaluation.created_at.desc()).limit(1))
            if existing:
                evaluation = existing.payload
            else:
                async with httpx.AsyncClient(timeout=settings.agent1_timeout_seconds) as client:
                    response=await client.post(f"{settings.agent1_url}/internal/v1/evaluations", headers={"Authorization":f"Bearer {settings.internal_service_token}"}, json={"user_id":event.user_id,"payload":{"content_id":content.id,"content":content.content,"content_type":content.content_type,"platform":content.platform,"language":content.language,"metadata":content.metadata_json or {}}})
                    response.raise_for_status(); data=response.json()
                evaluation=data.get("evaluation",data)
                db.add(ContentEvaluation(content_id=content.id,result=evaluation.get("result","INCONCLUSIVE"),payload=evaluation,evaluation_version=evaluation.get("evaluation_version","1.0.0")))
            job.stage="agent2"; await db.commit()
            await _run_agent2_async(db,event.user_id)
            job.status="completed"; job.stage="completed"; job.error=None
            await db.commit()
        except Exception as exc:
            job.status="failed"; job.error=f"{type(exc).__name__}: {str(exc)[:500]}"; await db.commit(); raise

async def _run_agent2_async(db, user_id: str, window_days: int=30):
    cutoff=datetime.now(timezone.utc)-timedelta(days=window_days)
    rows=(await db.execute(select(ExposureEvent, ContentEvaluation).join(ContentEvaluation, ContentEvaluation.content_id==ExposureEvent.content_id).where(ExposureEvent.user_id==user_id,ExposureEvent.occurred_at>=cutoff))).all()
    events=[]
    for ev, ce in rows:
        p=ce.payload
        events.append(Agent2Event(occurred_at=ev.occurred_at, evaluation_result=p.get("result","INCONCLUSIVE"), misinformation_score=p.get("misinformation",{}).get("score",0), disturbing_score=p.get("disturbing_content",{}).get("score",0), fear_anxiety_score=p.get("fear_anxiety",{}).get("score",0)))
    result=Agent2().evaluate(user_id,events,window_days).model_dump(mode="json")
    db.add(UserIntelligence(user_id=user_id,window_days=window_days,payload=result))
    profile=await db.get(UserProfile,user_id)
    if profile: profile.latest_intelligence=result
    pref=await db.get(NotificationPreference,user_id)
    user=await db.get(User,user_id)
    if pref and user and pref.email_enabled and pref.threshold_alerts_enabled and result["overall_exposure_index"] >= pref.threshold:
        key=f"threshold:{user_id}:{result['generated_at'][:10]}"
        exists=await db.scalar(select(NotificationDelivery).where(NotificationDelivery.idempotency_key==key))
        if not exists:
            delivery=NotificationDelivery(user_id=user_id,kind="threshold",idempotency_key=key,payload={"email":user.email,"report":result})
            db.add(delivery); await db.flush()
            db.add(OutboxEvent(topic="send_email",payload={"delivery_id":delivery.id}))


def process_exposure(event_id: str, job_id: str): asyncio.run(_process_exposure_async(event_id,job_id))

async def _send_email_async(delivery_id: str):
    async with SessionLocal() as db:
        d=await db.get(NotificationDelivery,delivery_id)
        if not d or d.status=="sent": return
        if not settings.email_enabled or not settings.smtp_host:
            d.status="skipped"; await db.commit(); return
        email=d.payload.get("email")
        if not email: d.status="skipped"; await db.commit(); return
        report=d.payload.get("report",{})
        msg=EmailMessage(); msg["Subject"]="Your exposure summary"; msg["From"]=settings.smtp_from; msg["To"]=email
        msg.set_content("Your exposure summary is ready.\n\n" + str(report) + "\n\nThis is an informational exposure summary, not a medical assessment.")
        with smtplib.SMTP(settings.smtp_host,settings.smtp_port) as smtp:
            smtp.starttls()
            if settings.smtp_username: smtp.login(settings.smtp_username,settings.smtp_password or "")
            smtp.send_message(msg)
        d.status="sent"; d.sent_at=datetime.now(timezone.utc); await db.commit()

def send_email(delivery_id: str): asyncio.run(_send_email_async(delivery_id))

async def _dispatch_outbox_async():
    from app.queue import ingestion_queue, notifications_queue
    async with SessionLocal() as db:
        rows=(await db.execute(select(OutboxEvent).where(OutboxEvent.status=="pending").order_by(OutboxEvent.created_at).limit(100))).scalars().all()
        for row in rows:
            try:
                if row.topic=="process_exposure":
                    ingestion_queue.enqueue(process_exposure,row.payload["event_id"],row.payload["job_id"],job_id=row.payload["job_id"], result_ttl=86400, failure_ttl=604800, retry=Retry(max=3, interval=[10, 60, 300]))
                elif row.topic=="send_email":
                    notifications_queue.enqueue(send_email,row.payload["delivery_id"], result_ttl=86400, failure_ttl=604800, retry=Retry(max=3, interval=[10, 60, 300]))
                row.status="published"; row.published_at=datetime.now(timezone.utc); row.attempts+=1
            except DuplicateJobError:
                # A previous dispatcher attempt already published this deterministic job ID.
                row.status="published"; row.published_at=datetime.now(timezone.utc); row.attempts+=1
        await db.commit()

def dispatch_outbox(): asyncio.run(_dispatch_outbox_async())

async def _schedule_reports_async():
    from sqlalchemy import and_
    from datetime import timedelta
    now=datetime.now(timezone.utc)
    async with SessionLocal() as db:
        due=(await db.execute(select(NotificationPreference).where(
            NotificationPreference.email_enabled.is_(True),
            NotificationPreference.report_frequency != "off",
            NotificationPreference.next_report_at.is_not(None),
            NotificationPreference.next_report_at <= now,
        ).limit(200))).scalars().all()
        for pref in due:
            user=await db.get(User,pref.user_id)
            if user and user.email:
                key=f"scheduled:{pref.user_id}:{pref.next_report_at.isoformat()}"
                exists=await db.scalar(select(NotificationDelivery).where(NotificationDelivery.idempotency_key==key))
                if not exists:
                    profile=await db.get(UserProfile,pref.user_id)
                    report=profile.latest_intelligence if profile and profile.latest_intelligence else {"status":"No exposure report has been generated yet"}
                    delivery=NotificationDelivery(user_id=pref.user_id,kind="scheduled",idempotency_key=key,payload={"email":user.email,"report":report})
                    db.add(delivery); await db.flush()
                    db.add(OutboxEvent(topic="send_email",payload={"delivery_id":delivery.id}))
            if pref.report_frequency=="daily": pref.next_report_at=now+timedelta(days=1)
            elif pref.report_frequency=="weekly": pref.next_report_at=now+timedelta(days=7)
            elif pref.report_frequency=="monthly": pref.next_report_at=now+timedelta(days=30)
            else: pref.next_report_at=None
        await db.commit()

def schedule_reports(): asyncio.run(_schedule_reports_async())

if __name__=="__main__":
    from app.queue import ingestion_queue, notifications_queue
    Worker([ingestion_queue, notifications_queue], connection=redis_conn).work()

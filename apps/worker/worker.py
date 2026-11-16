from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import httpx
from redis import Redis
from rq import Queue, Retry, Worker
from rq.exceptions import NoSuchJobError
from sqlalchemy import select

from apps.api.app.core.config import settings
from apps.api.app.db import SessionLocal
from app.models import (
    ContentEvaluation, ContentItem, ExposureEvent, NotificationDelivery,
    NotificationPreference, OutboxEvent, User, UserIntelligence, UserProfile,
    WorkflowJob,
)
from agent2_adapter import evaluate_user_exposure


redis_conn = Redis.from_url(settings.valkey_url)
ingestion_queue = Queue("ingestion", connection=redis_conn, default_timeout=900)
notifications_queue = Queue("notifications", connection=redis_conn, default_timeout=300)


async def _process_exposure(event_id: str, job_id: str):
    async with SessionLocal() as db:
        event = await db.get(ExposureEvent, event_id)
        job = await db.get(WorkflowJob, job_id)
        if event is None or job is None:
            return
        if job.status == "completed":
            return
        content = await db.get(ContentItem, event.content_id)
        if content is None:
            raise RuntimeError(f"Content {event.content_id} does not exist")

        job.status, job.stage = "processing", "agent1"
        job.error = None
        await db.commit()

        try:
            evaluation_row = await db.scalar(
                select(ContentEvaluation)
                .where(ContentEvaluation.content_id == content.id)
                .order_by(ContentEvaluation.created_at.desc())
                .limit(1)
            )
            if evaluation_row is None:
                async with httpx.AsyncClient(timeout=settings.agent1_timeout_seconds) as client:
                    response = await client.post(
                        f"{settings.agent1_url.rstrip('/')}/internal/v1/evaluations",
                        headers={"Authorization": f"Bearer {settings.internal_service_token.get_secret_value()}"},
                        json={"user_id": event.user_id, "payload": {
                            "content_id": content.id,
                            "content": content.content,
                            "content_type": content.content_type,
                            "platform": content.platform,
                            "language": content.language,
                            "metadata": content.metadata_json or {},
                        }},
                    )
                    response.raise_for_status()
                    body = response.json()
                evaluation = body.get("evaluation", body)
                if not isinstance(evaluation, dict) or "result" not in evaluation:
                    raise RuntimeError("Agent 1 returned an unexpected response schema")
                evaluation_row = ContentEvaluation(
                    content_id=content.id,
                    result=evaluation["result"],
                    payload=evaluation,
                    evaluation_version=evaluation.get("evaluation_version", "unknown"),
                )
                db.add(evaluation_row)
                await db.flush()
            else:
                evaluation = evaluation_row.payload

            job.stage = "agent2"
            await db.commit()

            # Agent 2 is deliberately a hard dependency. Do not silently mark a
            # workflow complete with a fabricated or empty intelligence report.
            await _run_agent2(db, event.user_id)
            job.status, job.stage, job.error = "completed", "completed", None
            await db.commit()
        except Exception:
            await db.rollback()
            job = await db.get(WorkflowJob, job_id)
            if job:
                job.error = "Processing attempt failed; RQ retry policy will decide the final outcome."
                job.status = "retrying"
                await db.commit()
            raise


async def _run_agent2(db, user_id: str, window_days: int | None = None):
    window_days = window_days or settings.default_report_window_days
    cutoff = datetime.now(timezone.utc) - timedelta(days=window_days)
    rows = (await db.execute(
        select(ExposureEvent, ContentEvaluation)
        .join(ContentEvaluation, ContentEvaluation.content_id == ExposureEvent.content_id)
        .where(
            ExposureEvent.user_id == user_id,
            ExposureEvent.occurred_at >= cutoff,
        )
        .order_by(ExposureEvent.occurred_at.asc())
    )).all()

    events = []
    for exposure, evaluation in rows:
        p = evaluation.payload or {}
        events.append({
            "event_id": exposure.id,
            "content_id": exposure.content_id,
            "event_type": exposure.event_type,
            "occurred_at": exposure.occurred_at.isoformat(),
            "evaluation": p,
        })

    # This call intentionally fails until the actual Agent 2 code is wired in.
    result = evaluate_user_exposure(user_id, events, window_days)

    db.add(UserIntelligence(user_id=user_id, window_days=window_days, payload=result))
    profile = await db.get(UserProfile, user_id)
    if profile:
        profile.latest_intelligence = result

    pref = await db.get(NotificationPreference, user_id)
    user = await db.get(User, user_id)
    if (
        pref and user and user.email and pref.email_enabled
        and pref.threshold_alerts_enabled
        and float(result.get("overall_exposure_index", 0)) >= pref.threshold
    ):
        day_key = datetime.now(timezone.utc).date().isoformat()
        delivery_key = f"threshold:{user_id}:{day_key}"
        exists = await db.scalar(
            select(NotificationDelivery).where(NotificationDelivery.idempotency_key == delivery_key)
        )
        if not exists:
            delivery = NotificationDelivery(
                user_id=user_id,
                kind="threshold",
                idempotency_key=delivery_key,
                payload={"email": user.email, "report": result},
            )
            db.add(delivery)
            await db.flush()
            db.add(OutboxEvent(topic="send_email", payload={"delivery_id": delivery.id}, status="pending"))


def process_exposure(event_id: str, job_id: str):
    asyncio.run(_process_exposure(event_id, job_id))


async def _send_email(delivery_id: str):
    import resend

    async with SessionLocal() as db:
        delivery = await db.get(NotificationDelivery, delivery_id)
        if delivery is None or delivery.status == "sent":
            return
        if not settings.email_enabled:
            delivery.status = "skipped"
            await db.commit()
            return
        if settings.resend_api_key is None:
            raise RuntimeError("RESEND_API_KEY is not configured")
        recipient = delivery.payload.get("email")
        if not recipient:
            delivery.status = "skipped"
            await db.commit()
            return

        resend.api_key = settings.resend_api_key.get_secret_value()
        report = delivery.payload.get("report", {})
        html = (
            "<h2>Your exposure summary</h2>"
            f"<pre>{_html_escape(str(report))}</pre>"
            "<p>This is an informational exposure summary, not a medical assessment.</p>"
        )
        response = await resend.Emails.send_async({
            "from": settings.email_from,
            "to": [recipient],
            "subject": "Your exposure summary",
            "html": html,
        })
        delivery.status = "sent"
        delivery.sent_at = datetime.now(timezone.utc)
        payload = dict(delivery.payload or {})
        payload["resend_response"] = str(response)
        delivery.payload = payload
        await db.commit()


def _html_escape(value: str) -> str:
    import html
    return html.escape(value)


def send_email(delivery_id: str):
    asyncio.run(_send_email(delivery_id))


if __name__ == "__main__":
    Worker([ingestion_queue, notifications_queue], connection=redis_conn).work()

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
from apps.api.app.models import (
    ContentEvaluation, ContentItem, ExposureEvent, NotificationDelivery,
    NotificationPreference, OutboxEvent, User, UserIntelligence, UserProfile,
    WorkflowJob,
)
from apps.worker.agent2_adapter import evaluate_user_exposure

from uuid import uuid4

from apps.api.app.models import IntelligenceHistory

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
            await _run_agent2(db, event.user_id, event.id)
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


def process_exposure(event_id: str, job_id: str):
    asyncio.run(_process_exposure(event_id, job_id))



async def _run_agent2(
    db,
    user_id: str,
    trigger_event_id: str,
    window_days: int | None = None,
):
    window_days = window_days or settings.default_report_window_days
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=window_days)

    # A retry for an event already recorded in history must not
    # create another intelligence update.
    existing_history = await db.scalar(
        select(IntelligenceHistory).where(
            IntelligenceHistory.trigger_event_id == trigger_event_id
        )
    )

    if existing_history is not None:
        return

    # Lock the user's current snapshot while calculating the replacement.
    previous_row = await db.scalar(
        select(UserIntelligence)
        .where(UserIntelligence.user_id == user_id)
        .with_for_update()
    )

    previous_state = previous_row.payload if previous_row else None
    previous_history_state = previous_state or {}

    latest_evaluation_id = (
        select(ContentEvaluation.id)
        .where(ContentEvaluation.content_id == ExposureEvent.content_id)
        .order_by(ContentEvaluation.created_at.desc())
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
                ExposureEvent.occurred_at <= now,
            )
            .order_by(ExposureEvent.occurred_at.asc())
        )
    ).all()

    events = [
        {
            "event_id": exposure.id,
            "content_id": exposure.content_id,
            "event_type": exposure.event_type,
            "occurred_at": exposure.occurred_at.isoformat(),
            "evaluation": evaluation.payload if evaluation else {},
        }
        for exposure, evaluation in rows
    ]

    result = evaluate_user_exposure(
        user_id=user_id,
        events=events,
        window_days=window_days,
        previous_state=previous_state,
    )

    # Replace the single current snapshot for this user.
    if previous_row is None:
        previous_row = UserIntelligence(
            user_id=user_id,
            window_days=window_days,
            payload=result,
            state_version=result["state_version"],
            methodology_version=result["methodology_version"],
            generated_at=now,
        )
        db.add(previous_row)
    else:
        previous_row.window_days = window_days
        previous_row.payload = result
        previous_row.state_version = result["state_version"]
        previous_row.methodology_version = result["methodology_version"]
        previous_row.generated_at = now

    # Keep an immutable record of which exposure triggered this update.
    db.add(
        IntelligenceHistory(
            id=str(uuid4()),
            user_id=user_id,
            trigger_event_id=trigger_event_id,
            previous_state=previous_history_state,
            new_state=result,
            events_processed=len(events),
            methodology_version=result["methodology_version"],
            state_version=result["state_version"],
        )
    )

    # Do not commit here. The caller commits the snapshot, history,
    # and workflow completion together.
    await db.flush()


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

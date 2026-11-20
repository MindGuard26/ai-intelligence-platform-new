
from __future__ import annotations

import asyncio
import html
import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import resend
from redis import Redis
from rq import Queue, Worker
from sqlalchemy import select

from apps.api.app.core.config import settings
from apps.api.app.db import SessionLocal
from apps.api.app.models import (
    ContentEvaluation,
    ContentItem,
    ExposureEvent,
    IntelligenceHistory,
    NotificationDelivery,
    User,
    UserIntelligence,
    UserProfile,
    WorkflowJob,
)
from apps.worker.agent2_adapter import evaluate_user_exposure

import selectors
import sys


logger = logging.getLogger(__name__)

def _run_async_compat(coro):
    """Run async database operations with a compatible Windows event loop."""
    if sys.platform == "win32":
        with asyncio.Runner(
            loop_factory=lambda: asyncio.SelectorEventLoop(
                selectors.SelectSelector()
            )
        ) as runner:
            return runner.run(coro)

    return asyncio.run(coro)

redis_conn = Redis.from_url(settings.valkey_url)

ingestion_queue = Queue(
    "ingestion",
    connection=redis_conn,
    default_timeout=900,
)

notifications_queue = Queue(
    "notifications",
    connection=redis_conn,
    default_timeout=300,
)



async def _process_exposure(
    event_id: str,
    job_id: str,
) -> None:
    async with SessionLocal() as db:
        event = await db.get(ExposureEvent, event_id)
        job = await db.get(WorkflowJob, job_id)

        if event is None:
            raise RuntimeError(
                f"Exposure event {event_id} does not exist"
            )

        if job is None:
            raise RuntimeError(
                f"Workflow job {job_id} does not exist"
            )

        if job.event_id != event.id:
            raise RuntimeError(
                "Workflow job does not belong to this event"
            )

        # Never restart terminal workflows.
        if job.status in {"completed", "failed", "cancelled"}:
            return

        content = await db.get(ContentItem, event.content_id)

        if content is None:
            raise RuntimeError(
                f"Content {event.content_id} does not exist"
            )

        expected_version = (
            settings.agent1_evaluation_version.strip()
        )

        if not expected_version:
            raise RuntimeError(
                "Agent 1 evaluation version is not configured"
            )

        job.status = "processing"
        job.stage = "agent1"
        job.error = None

        await db.commit()

        try:
            # Reuse only an evaluation from the expected version.
            evaluation_row = await db.scalar(
                select(ContentEvaluation)
                .where(
                    ContentEvaluation.content_id == content.id,
                    ContentEvaluation.evaluation_version
                    == expected_version,
                )
                .order_by(
                    ContentEvaluation.created_at.desc(),
                    ContentEvaluation.id.desc(),
                )
                .limit(1)
            )

            if evaluation_row is None:
                async with httpx.AsyncClient(
                    timeout=settings.agent1_timeout_seconds
                ) as client:
                    response = await client.post(
                        (
                            f"{settings.agent1_url.rstrip('/')}"
                            "/internal/v1/evaluations"
                        ),
                        headers={
                            "Authorization": (
                                "Bearer "
                                + settings.internal_service_token
                                .get_secret_value()
                            )
                        },
                        json={
                            "user_id": event.user_id,
                            "payload": {
                                "content_id": content.id,
                                "content": content.content,
                                "content_type": content.content_type,
                                "platform": content.platform,
                                "language": content.language,
                                "metadata": content.metadata_json or {},
                            },
                        },
                    )

                    response.raise_for_status()
                    body = response.json()

                evaluation = body.get("evaluation", body)


                if evaluation.get("result") not in {
                    "HIT",
                    "MISS",
                    "INCONCLUSIVE",
                }:
                    raise RuntimeError(
                        "Agent 1 returned an invalid evaluation result"
                    )

                returned_version = evaluation.get(
                    "evaluation_version"
                )

                if returned_version != expected_version:
                    raise RuntimeError(
                        "Agent 1 evaluation version mismatch: "
                        f"expected {expected_version}, "
                        f"received {returned_version!r}"
                    )

                eligibility = evaluation.get(
                    "dimension_eligibility"
                )

                required_dimensions = {
                    "misinformation",
                    "disturbing_content",
                    "fear_anxiety",
                }

                if (
                    not isinstance(eligibility, dict)
                    or not required_dimensions.issubset(eligibility)
                    or any(
                        not isinstance(eligibility[key], bool)
                        for key in required_dimensions
                    )
                ):
                    raise RuntimeError(
                        "Agent 1 returned invalid dimension eligibility"
                    )

                evaluation_row = ContentEvaluation(
                    content_id=content.id,
                    result=evaluation["result"],
                    payload=evaluation,
                    evaluation_version=returned_version,
                )

                db.add(evaluation_row)
                await db.flush()

            else:
                evaluation = evaluation_row.payload

                if not isinstance(evaluation, dict):
                    raise RuntimeError(
                        "Stored Agent 1 evaluation payload is invalid"
                    )

                if evaluation.get("evaluation_version") != expected_version:
                    raise RuntimeError(
                        "Stored evaluation payload version mismatch"
                    )

                eligibility = evaluation.get("dimension_eligibility")

                required_dimensions = {
                    "misinformation",
                    "disturbing_content",
                    "fear_anxiety",
                }

                if (
                    not isinstance(eligibility, dict)
                    or not required_dimensions.issubset(eligibility)
                    or any(
                        not isinstance(eligibility[key], bool)
                        for key in required_dimensions
                    )
                ):
                    raise RuntimeError(
                        "Stored evaluation has invalid dimension eligibility"
                    )

                if evaluation.get("result") not in {
                    "HIT",
                    "MISS",
                    "INCONCLUSIVE",
                }:
                    raise RuntimeError(
                        "Stored evaluation has an invalid result"
                    )

            job.stage = "agent2"
            await db.commit()

            # Agent 2 is a required workflow step.
            await _run_agent2(
                db=db,
                user_id=event.user_id,
                trigger_event_id=event.id,
            )

            job.status = "completed"
            job.stage = "completed"
            job.error = None

            await db.commit()

            logger.info(
                "Exposure workflow completed: %s",
                event.id,
            )

        except Exception:
            await db.rollback()

            job = await db.get(WorkflowJob, job_id)

            if (
                job is not None
                and job.status not in {
                    "completed",
                    "failed",
                    "cancelled",
                }
            ):
                job.error = (
                    "Processing attempt failed; "
                    "RQ retry policy will decide the final outcome."
                )
                job.status = "retrying"
                await db.commit()

            logger.exception(
                "Exposure workflow failed: %s",
                event_id,
            )

            raise
        



def mark_workflow_failed(
    job,
    connection,
    exception_type,
    exception_value,
    traceback,
):
    """
    Mark a workflow failed only after RQ has exhausted retries.
    """

    if job is None:
        logger.error("RQ failure callback received no job")
        return

    # RQ invokes this callback on retryable failures too.
    retries_left = getattr(job, "retries_left", None)

    if retries_left is not None and retries_left > 0:
        logger.info(
            "Workflow %s failed, but %s RQ retries remain. "
            "Keeping workflow retryable.",
            job.id,
            retries_left,
        )
        return

    event_id = None
    job_id = None

    if len(job.args) >= 2:
        event_id, job_id = job.args[:2]

    if not event_id or not job_id:
        logger.error(
            "RQ failure callback received invalid job arguments: %s",
            job.id,
        )
        return

    async def _mark_failed():

        async with SessionLocal() as db:

            workflow = await db.get(
                WorkflowJob,
                str(job_id),
            )

            if workflow is None:
                logger.error(
                    "Cannot mark failed workflow; job %s does not exist",
                    job_id,
                )
                return

            if workflow.event_id != str(event_id):
                logger.error(
                    "RQ failure callback event/job mismatch: %s",
                    job_id,
                )
                return

            if workflow.status in {"completed", "cancelled"}:
                return

            workflow.status = "failed"
            workflow.stage = "failed"

            workflow.error = (
                f"RQ exhausted retries: "
                f"{exception_type}: {exception_value}"
            )[:2000]

            await db.commit()

            logger.error(
                "Workflow permanently failed after RQ retries: %s",
                job_id,
            )

    try:
        _run_async_compat(_mark_failed())

    except Exception:
        logger.exception(
            "Could not persist terminal failure for event %s",
            event_id,
        )



def process_exposure(
    event_id: str,
    job_id: str,
) -> None:
    _run_async_compat(
        _process_exposure(event_id, job_id)
    )


async def _run_agent2(
    db,
    user_id: str,
    trigger_event_id: str,
    window_days: int | None = None,
) -> None:

    window_days = (
        window_days or settings.default_report_window_days
    )

    if not 1 <= window_days <= 365:
        raise ValueError("window_days must be between 1 and 365")

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=window_days)

    # Lock the stable user row. This also handles the first intelligence
    # snapshot, where no UserIntelligence row exists to lock yet.
    user = await db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
    )

    if user is None:
        raise RuntimeError(
            f"Cannot update intelligence: user {user_id} does not exist"
        )

    # Check idempotency after acquiring the user lock.
    existing_history = await db.scalar(
        select(IntelligenceHistory).where(
            IntelligenceHistory.trigger_event_id == trigger_event_id
        )
    )

    if existing_history is not None:
        return

    # Load the user's existing snapshot.
    previous_row = await db.scalar(
        select(UserIntelligence)
        .where(UserIntelligence.user_id == user_id)
        .with_for_update()
    )

    previous_state = (
        previous_row.payload
        if previous_row is not None
        else None
    )

    previous_history_state = previous_state or {}

    # Select the latest evaluation for each content item.
    
    expected_version = settings.agent1_evaluation_version.strip()

    latest_evaluation_id = (
        select(ContentEvaluation.id)
        .where(
            ContentEvaluation.content_id == ExposureEvent.content_id,
            ContentEvaluation.evaluation_version == expected_version,
        )
        .order_by(
            ContentEvaluation.created_at.desc(),
            ContentEvaluation.id.desc(),
        )
        .limit(1)
        .correlate(ExposureEvent)
        .scalar_subquery()
    )


    # Recalculate the complete current rolling window.
    # Agent 2 uses previous_state for versioning, not score accumulation.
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
            .order_by(
                ExposureEvent.occurred_at.asc(),
                ExposureEvent.id.asc(),
            )
        )
    ).all()

    events = [
        {
            "event_id": exposure.id,
            "content_id": exposure.content_id,
            "event_type": exposure.event_type,
            "occurred_at": exposure.occurred_at.isoformat(),
            "evaluation": (
                evaluation.payload
                if evaluation is not None
                else {}
            ),
        }
        for exposure, evaluation in rows
    ]

    result = evaluate_user_exposure(
        user_id=user_id,
        events=events,
        window_days=window_days,
        previous_state=previous_state,
    )

    # Update or create the single current snapshot for this user.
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
        previous_row.methodology_version = result[
            "methodology_version"
        ]
        previous_row.generated_at = now

    # Keep the profile's latest report in sync.
    profile = await db.get(UserProfile, user_id)

    if profile is None:
        profile = UserProfile(
            user_id=user_id,
            preferences={},
        )
        db.add(profile)

    profile.latest_intelligence = result

    # Immutable history record for this triggering exposure.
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

    # No commit here. The caller commits the snapshot, profile,
    # history, and workflow completion together.
    await db.flush()


async def _send_email(
    delivery_id: str,
) -> None:

    async with SessionLocal() as db:
        delivery = await db.get(
            NotificationDelivery,
            delivery_id,
        )

        if delivery is None or delivery.status == "sent":
            return

        if not settings.email_enabled:
            delivery.status = "skipped"
            await db.commit()
            return

        if settings.resend_api_key is None:
            raise RuntimeError(
                "RESEND_API_KEY is not configured"
            )

        recipient = delivery.payload.get("email")

        if not recipient:
            delivery.status = "skipped"
            await db.commit()
            return

        resend.api_key = (
            settings.resend_api_key.get_secret_value()
        )

        report = delivery.payload.get("report", {})

        report_text = html.escape(str(report))

        message_html = (
            "<h2>Your exposure summary</h2>"
            f"<pre>{report_text}</pre>"
            "<p>"
            "This is an informational exposure summary, "
            "not a medical assessment."
            "</p>"
        )

        response = await resend.Emails.send_async(
            {
                "from": settings.email_from,
                "to": [recipient],
                "subject": "Your exposure summary",
                "html": message_html,
            }
        )

        delivery.status = "sent"
        delivery.sent_at = datetime.now(timezone.utc)

        payload = dict(delivery.payload or {})
        payload["resend_response"] = str(response)
        delivery.payload = payload

        await db.commit()


def send_email(
    delivery_id: str,
) -> None:
    _run_async_compat(
        _send_email(delivery_id)
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    Worker(
        [ingestion_queue, notifications_queue],
        connection=redis_conn,
    ).work()

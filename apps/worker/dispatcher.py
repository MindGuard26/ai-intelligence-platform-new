from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from redis import Redis
from rq import Queue, Retry
from rq.exceptions import DuplicateJobError
from sqlalchemy import and_, or_, select

from apps.api.app.core.config import settings
from apps.api.app.db import SessionLocal
from apps.api.app.models import ExposureEvent, OutboxEvent, WorkflowJob
from apps.worker.worker import (
    mark_workflow_failed,
    process_exposure,
    send_email,
)


logger = logging.getLogger(__name__)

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

ACTIVE_WORKFLOW_STATUSES = ("queued", "processing", "retrying")


async def has_older_unfinished_job(
    db,
    user_id: str,
    current_job: WorkflowJob,
) -> bool:
    """
    Return True when this user has an older workflow that is still active.

    Failed and cancelled workflows are terminal and must not block FIFO.
    """
    older_job_id = await db.scalar(
        select(WorkflowJob.id)
        .join(
            ExposureEvent,
            ExposureEvent.id == WorkflowJob.event_id,
        )
        .where(
            ExposureEvent.user_id == user_id,
            WorkflowJob.status.in_(ACTIVE_WORKFLOW_STATUSES),
            or_(
                WorkflowJob.created_at < current_job.created_at,
                and_(
                    WorkflowJob.created_at == current_job.created_at,
                    WorkflowJob.id < current_job.id,
                ),
            ),
        )
        .limit(1)
    )

    return older_job_id is not None


async def dispatch_once(batch_size: int = 100) -> None:
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(OutboxEvent)
                .where(OutboxEvent.status == "pending")
                .order_by(
                    OutboxEvent.created_at.asc(),
                    OutboxEvent.id.asc(),
                )
                .with_for_update(skip_locked=True)
                .limit(batch_size)
            )
        ).scalars().all()

        for row in rows:
            try:
                if row.topic == "process_exposure":
                    event_id = row.payload.get("event_id")
                    job_id = row.payload.get("job_id")

                    if not event_id or not job_id:
                        row.status = "dead"
                        row.attempts += 1
                        logger.error(
                            "Invalid process_exposure outbox payload: %s",
                            row.id,
                        )
                        continue

                    event = await db.get(ExposureEvent, event_id)

                    job = await db.scalar(
                        select(WorkflowJob).where(
                            WorkflowJob.event_id == event_id
                        )
                    )

                    if event is None or job is None:
                        row.status = "dead"
                        row.attempts += 1
                        logger.error(
                            "Exposure event or workflow job missing: %s",
                            event_id,
                        )
                        continue

                    if job.id != job_id:
                        row.status = "dead"
                        row.attempts += 1
                        logger.error(
                            "Workflow job ID mismatch for event %s",
                            event_id,
                        )
                        continue

                    if job.status == "completed":
                        row.status = "published"
                        row.published_at = datetime.now(timezone.utc)
                        row.attempts += 1
                        continue

                    if job.status in {"failed", "cancelled"}:
                        # Do not silently requeue a terminal workflow.
                        row.status = "dead"
                        row.attempts += 1
                        logger.warning(
                            "Not dispatching terminal workflow %s (%s)",
                            job.id,
                            job.status,
                        )
                        continue

                    if await has_older_unfinished_job(
                        db=db,
                        user_id=event.user_id,
                        current_job=job,
                    ):
                        # Keep this outbox event pending. It will be retried
                        # after the older workflow reaches a terminal state.
                        continue

                    ingestion_queue.enqueue(
                        process_exposure,
                        event_id,
                        job_id,
                        job_id=job_id,
                        retry=Retry(
                            max=3,
                            interval=[10, 60, 300],
                        ),
                        result_ttl=86400,
                        failure_ttl=604800,
                        on_failure=mark_workflow_failed,
                    )

                elif row.topic == "send_email":
                    delivery_id = row.payload.get("delivery_id")

                    if not delivery_id:
                        row.status = "dead"
                        row.attempts += 1
                        logger.error(
                            "Invalid send_email outbox payload: %s",
                            row.id,
                        )
                        continue

                    notifications_queue.enqueue(
                        send_email,
                        delivery_id,
                        job_id=f"email-{delivery_id}",
                        retry=Retry(
                            max=3,
                            interval=[30, 120, 600],
                        ),
                        result_ttl=86400,
                        failure_ttl=604800,
                    )

                else:
                    row.status = "dead"
                    row.attempts += 1
                    logger.error(
                        "Unsupported outbox topic: %s",
                        row.topic,
                    )
                    continue

                row.status = "published"
                row.published_at = datetime.now(timezone.utc)
                row.attempts += 1

            except DuplicateJobError:
                # The deterministic RQ job ID already exists.
                row.status = "published"
                row.published_at = datetime.now(timezone.utc)
                row.attempts += 1

            except Exception:
                # Leave it pending for a future dispatcher iteration.
                row.attempts += 1
                logger.exception(
                    "Failed to dispatch outbox event %s",
                    row.id,
                )

        await db.commit()


async def main() -> None:
    logger.info("Outbox dispatcher started")

    while True:
        try:
            await dispatch_once()
        except Exception:
            logger.exception("Dispatcher iteration failed")

        await asyncio.sleep(settings.outbox_poll_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
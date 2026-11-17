import asyncio
from datetime import datetime, timezone

from redis import Redis
from rq import Queue, Retry
from sqlalchemy import select

from apps.api.app.core.config import settings
from apps.api.app.db import SessionLocal
from apps.api.app.models import OutboxEvent
from apps.worker.worker import process_exposure, send_email

from rq.exceptions import DuplicateJobError

redis_conn = Redis.from_url(settings.valkey_url)
ingestion_queue = Queue("ingestion", connection=redis_conn, default_timeout=900)
notifications_queue = Queue("notifications", connection=redis_conn, default_timeout=300)


async def dispatch_once(batch_size: int = 100):
    async with SessionLocal() as db:
        # SKIP LOCKED prevents two dispatchers from claiming the same pending rows.
        rows = (await db.execute(
            select(OutboxEvent)
            .where(OutboxEvent.status == "pending")
            .order_by(OutboxEvent.created_at)
            .with_for_update(skip_locked=True)
            .limit(batch_size)
        )).scalars().all()

        for row in rows:
            try:
                if row.topic == "process_exposure":
                    ingestion_queue.enqueue(
                        process_exposure,
                        row.payload["event_id"],
                        row.payload["job_id"],
                        job_id=row.payload["job_id"],
                        retry=Retry(max=3, interval=[10, 60, 300]),
                        result_ttl=86400,
                        failure_ttl=604800,
                    )
                elif row.topic == "send_email":
                    notifications_queue.enqueue(
                        send_email,
                        row.payload["delivery_id"],
                        job_id=f"email-{row.payload['delivery_id']}",
                        retry=Retry(max=3, interval=[30, 120, 600]),
                        result_ttl=86400,
                        failure_ttl=604800,
                    )
                else:
                    row.status = "dead"
                    row.attempts += 1
                    continue
                row.status = "published"
                row.published_at = datetime.now(timezone.utc)
                row.attempts += 1
            except DuplicateJobError:
                # The job ID already exists in RQ.
                # Treat it as published to avoid endless re-enqueue attempts.
                row.status = "published"
                row.published_at = datetime.now(timezone.utc)
                row.attempts += 1

            except Exception:
                row.attempts += 1
                # Keep pending so a transient Redis failure can be retried.
        await db.commit()


async def main():
    import asyncio
    while True:
        await dispatch_once()
        await asyncio.sleep(settings.outbox_poll_seconds)


if __name__ == "__main__":
    asyncio.run(main())

import asyncio
from datetime import datetime, timedelta, timezone

import logging

from sqlalchemy import select

from apps.api.app.core.config import settings
from apps.api.app.db import SessionLocal
from apps.api.app.models import NotificationDelivery, NotificationPreference, OutboxEvent, User, UserProfile

logger = logging.getLogger(__name__)

async def schedule_once(batch_size: int = 200):
    now = datetime.now(timezone.utc)
    async with SessionLocal() as db:
        due = (await db.execute(
            select(NotificationPreference)
            .where(
                NotificationPreference.email_enabled.is_(True),
                NotificationPreference.report_frequency != "off",
                NotificationPreference.next_report_at.is_not(None),
                NotificationPreference.next_report_at <= now,
            )
            .order_by(NotificationPreference.next_report_at.asc())
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )).scalars().all()

        for pref in due:
            user = await db.get(User, pref.user_id)
            profile = await db.get(UserProfile, pref.user_id)
            if user and user.email:
                period = pref.next_report_at.isoformat()
                key = f"scheduled:{pref.user_id}:{period}"
                exists = await db.scalar(
                    select(NotificationDelivery).where(NotificationDelivery.idempotency_key == key)
                )
                if not exists:
                    report = profile.latest_intelligence if profile and profile.latest_intelligence else {
                        "status": "No exposure report has been generated yet"
                    }
                    delivery = NotificationDelivery(
                        user_id=pref.user_id,
                        kind="scheduled",
                        idempotency_key=key,
                        payload={"email": user.email, "report": report},
                    )
                    db.add(delivery)
                    await db.flush()
                    db.add(OutboxEvent(topic="send_email", payload={"delivery_id": delivery.id}, status="pending"))

            intervals = {
                "daily": timedelta(days=1),
                "weekly": timedelta(days=7),
                "monthly": timedelta(days=30),
            }
            pref.next_report_at = now + intervals.get(pref.report_frequency, timedelta(days=7))
        await db.commit()


async def main():
    poll_interval = max(
        settings.scheduler_poll_seconds,
        1,
    )

    retry_delay = poll_interval
    max_retry_delay = 300

    while True:
        try:
            await schedule_once()

            # Reset backoff after a successful run.
            retry_delay = poll_interval

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception(
                "Scheduler cycle failed; retrying in %s seconds",
                retry_delay,
            )

            await asyncio.sleep(retry_delay)

            retry_delay = min(
                retry_delay * 2,
                max_retry_delay,
            )

            continue

        await asyncio.sleep(poll_interval)

if __name__ == "__main__":
    asyncio.run(main())

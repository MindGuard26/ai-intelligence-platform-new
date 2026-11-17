from redis import Redis
from rq import Queue
from apps.api.app.core.config import settings
redis_conn = Redis.from_url(settings.valkey_url, decode_responses=False)
ingestion_queue = Queue("ingestion", connection=redis_conn, default_timeout=600)
notifications_queue = Queue("notifications", connection=redis_conn, default_timeout=300)

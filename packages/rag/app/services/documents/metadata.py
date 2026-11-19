
from datetime import datetime, timezone
from app.db.valkey import redis_client

DOCUMENT_PREFIX = "rag:document:"
DOCUMENT_INDEX = "rag:documents"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def document_key(document_id: str) -> str:
    return f"{DOCUMENT_PREFIX}{document_id}"


def create_document(
    document_id: str,
    filename: str,
    file_type: str,
    file_path: str,
    file_size: int,
) -> dict:
    now = utc_now()
    data = {
        "document_id": document_id,
        "filename": filename,
        "file_type": file_type,
        "file_path": file_path,
        "file_size": str(file_size),
        "status": "uploaded",
        "stage": "uploaded",
        "progress": "0",
        "total_items": "0",
        "total_vectors": "0",
        "total_batches": "0",
        "completed_batches": "0",
        "attempts": "0",
        "job_id": "",
        "error": "",
        "created_at": now,
        "updated_at": now,
        "started_at": "",
        "completed_at": "",
    }

    key = document_key(document_id)

    with redis_client.pipeline() as pipe:
        pipe.hset(key, mapping=data)
        pipe.sadd(DOCUMENT_INDEX, document_id)
        pipe.execute()

    return data


def get_document(document_id: str) -> dict | None:
    data = redis_client.hgetall(document_key(document_id))

    if not data:
        return None

    return {
        key.decode(): value.decode()
        for key, value in data.items()
    }


def update_document(document_id: str, **fields) -> None:
    fields["updated_at"] = utc_now()

    redis_client.hset(
        document_key(document_id),
        mapping={
            key: str(value) if value is not None else ""
            for key, value in fields.items()
        },
    )


def list_documents(limit: int = 100) -> list[dict]:
    document_ids = redis_client.smembers(DOCUMENT_INDEX)

    documents = []

    for raw_id in document_ids:
        document_id = raw_id.decode()
        data = get_document(document_id)

        if data:
            documents.append(data)

    documents.sort(
        key=lambda item: item["created_at"],
        reverse=True,
    )

    return documents[:limit]


def increment_attempts(document_id: str) -> int:
    attempts = redis_client.hincrby(
        document_key(document_id),
        "attempts",
        1,
    )
    update_document(document_id, updated_at=utc_now())
    return attempts

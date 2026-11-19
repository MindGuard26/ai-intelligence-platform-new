
from pathlib import Path
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from rq import Retry

from app.core.security import require_rag_token
from app.queue.rq import queue
from app.schemas.document import (
    UploadResponse,
    DocumentStatusResponse,
)
from app.services.documents.metadata import (
    create_document,
    get_document,
    update_document,
    list_documents,
)
from app.workers.jobs import index_document

from app.workers.jobs import index_document, mark_indexing_failed

router = APIRouter(
    prefix="/documents",
    tags=["Documents"],
)

UPLOAD_DIR = Path("app/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".json"}
MAX_FILE_SIZE = 10 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024


def enqueue_indexing(document: dict) -> str:
    attempt = int(document.get("attempts", "0")) + 1
    job_id = f"index-{document['document_id']}-{attempt}"

    job = queue.enqueue(
        index_document,
        document["document_id"],
        document["file_path"],
        document["filename"],
        job_id=job_id,
        job_timeout=1800,
        result_ttl=86400,
        failure_ttl=604800,
        retry=Retry(max=2, interval=[30, 120]),
        on_failure=mark_indexing_failed,
    )

    update_document(
        document["document_id"],
        status="queued",
        stage="queued",
        job_id=job.id,
        error="",
    )

    return job.id


@router.post(
    "",
    response_model=UploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    file: UploadFile = File(...),
    _=Depends(require_rag_token),
):
    filename = Path(file.filename or "").name

    if not filename:
        raise HTTPException(400, "A filename is required.")

    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(415, "Unsupported file type.")

    document_id = str(uuid4())
    saved_path = UPLOAD_DIR / f"{document_id}{extension}"
    total_size = 0
    metadata_created = False

    try:
        with saved_path.open("wb") as buffer:
            while chunk := await file.read(CHUNK_SIZE):
                total_size += len(chunk)

                if total_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        413,
                        "File exceeds the 10 MB upload limit.",
                    )

                buffer.write(chunk)

        if total_size == 0:
            raise HTTPException(400, "The uploaded file is empty.")

        document = create_document(
            document_id=document_id,
            filename=filename,
            file_type=extension,
            file_path=str(saved_path.resolve()),
            file_size=total_size,
        )
        metadata_created = True

        enqueue_indexing(document)

        return UploadResponse(
            document_id=document_id,
            filename=filename,
            status="queued",
        )

    except HTTPException:
        saved_path.unlink(missing_ok=True)
        raise

    except Exception as exc:
        saved_path.unlink(missing_ok=True)

        if metadata_created:
            update_document(
                document_id,
                status="failed",
                stage="queue",
                error="Document could not be queued.",
            )

        raise HTTPException(
            503,
            "Document could not be queued for indexing.",
        ) from exc

    finally:
        await file.close()


@router.get(
    "",
    response_model=list[DocumentStatusResponse],
)
def get_documents(
    limit: int = 100,
    _=Depends(require_rag_token),
):
    if not 1 <= limit <= 500:
        raise HTTPException(422, "Limit must be between 1 and 500.")

    return list_documents(limit)


@router.get(
    "/{document_id}",
    response_model=DocumentStatusResponse,
)
def get_document_status(
    document_id: str,
    _=Depends(require_rag_token),
):
    document = get_document(document_id)

    if not document:
        raise HTTPException(404, "Document not found.")

    return document


@router.post(
    "/{document_id}/retry",
    response_model=UploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def retry_document(
    document_id: str,
    _=Depends(require_rag_token),
):
    document = get_document(document_id)

    if not document:
        raise HTTPException(404, "Document not found.")

    if document["status"] != "failed":
        raise HTTPException(
            409,
            "Only failed documents can be retried.",
        )

    file_path = Path(document["file_path"])

    if not file_path.is_file():
        raise HTTPException(
            410,
            "The original uploaded file is no longer available.",
        )

    update_document(
        document_id,
        status="queued",
        stage="retrying",
        error="",
    )

    try:
        enqueue_indexing(document)
    except Exception as exc:
        update_document(
            document_id,
            status="failed",
            stage="queue",
            error="Retry could not be queued.",
        )
        raise HTTPException(
            503,
            "Retry could not be queued.",
        ) from exc

    return UploadResponse(
        document_id=document_id,
        filename=document["filename"],
        status="queued",
    )

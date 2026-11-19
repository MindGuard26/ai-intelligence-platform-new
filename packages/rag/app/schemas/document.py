
from pydantic import BaseModel


class UploadResponse(BaseModel):
    document_id: str
    filename: str
    status: str


class DocumentStatusResponse(BaseModel):
    document_id: str
    filename: str
    file_type: str
    file_size: str
    status: str
    stage: str
    progress: str
    total_items: str
    total_vectors: str
    total_batches: str
    completed_batches: str
    attempts: str
    job_id: str
    error: str
    created_at: str
    updated_at: str
    started_at: str
    completed_at: str

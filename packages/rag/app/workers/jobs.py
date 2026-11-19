
from math import ceil
from pathlib import Path

from app.core.config import settings
from app.events.models import EventType, RAGEvent
from app.events.printer import print_event
from app.services.batching.factory import BatcherFactory
from app.services.chunking.chunker import DocumentChunker
from app.services.embeddings.factory import EmbeddingFactory
from app.services.loaders.factory import LoaderFactory
from app.services.vectorstore.factory import VectorStoreFactory
from app.services.vectorstore.point_factory import PointBuilderFactory
from app.services.documents.metadata import (
    get_document,
    update_document,
    increment_attempts,
)

from app.services.documents.metadata import utc_now


def update_stage(document_id: str, stage: str) -> None:
    update_document(
        document_id,
        status="processing",
        stage=stage,
    )


def index_document(
    document_id: str,
    file_path: str,
    original_filename: str,
) -> None:
    vector_store = None

    try:
        metadata = get_document(document_id)

        if metadata is None:
            raise RuntimeError(
                f"Document metadata not found: {document_id}"
            )

        path = Path(file_path)

        if not path.is_file():
            raise FileNotFoundError(
                f"Uploaded file not found: {path.name}"
            )

        increment_attempts(document_id)

        update_document(
            document_id,
            status="processing",
            stage="starting",
            error="",
            started_at=utc_now(),
            completed_at="",
            progress=0,
            total_items=0,
            total_vectors=0,
            total_batches=0,
            completed_batches=0,
        )

        extension = Path(original_filename).suffix.lower()
        is_json = extension == ".json"

        vector_store = VectorStoreFactory.get_store()
        
        vector_store.create_collection()

        # Remove all vectors from a previous partial attempt.
        update_stage(document_id, "cleaning_previous_index")
        vector_store.delete_document(document_id)

        update_stage(document_id, "loading")

        print_event(
            RAGEvent(
                type=EventType.LOADER,
                message=f"Loading {extension} file...",
            )
        )

        loader = LoaderFactory.get_loader(file_path)
        documents = loader.load(file_path)

        if not documents:
            raise ValueError("No content found in the file.")

        update_stage(document_id, "chunking")

        if not is_json:
            documents = DocumentChunker().split(
                documents,
                on_event=print_event,
            )

        if not documents:
            raise ValueError(
                "No indexable documents were generated."
            )

        for index, document in enumerate(documents):
            document.metadata.update(
                {
                    "document_id": document_id,
                    "file_name": original_filename,
                    "file_type": extension,
                }
            )

            if not is_json:
                document.metadata["chunk_index"] = index

        batch_size = settings.EMBEDDING_BATCH_SIZE

        if batch_size <= 0:
            raise ValueError(
                "EMBEDDING_BATCH_SIZE must be greater than zero."
            )

        total_batches = ceil(len(documents) / batch_size)

        update_document(
            document_id,
            total_items=len(documents),
            total_batches=total_batches,
            progress=0,
        )

        embedding_provider = EmbeddingFactory.get_provider()
        point_builder = PointBuilderFactory.get_builder()
        batcher = BatcherFactory.get_batcher()

        total_vectors = 0
        completed_batches = 0

        for batch_number, document_batch in enumerate(
            batcher.batch(documents, batch_size),
            start=1,
        ):
            update_stage(document_id, "embedding")

            texts = [
                document.page_content
                for document in document_batch
            ]

            vectors = embedding_provider.embed_documents(texts)

            if len(vectors) != len(document_batch):
                raise RuntimeError(
                    "Embedding count does not match document count."
                )

            points = point_builder.build(
                document_batch,
                vectors,
            )

            update_stage(document_id, "upserting")

            vector_store.upsert(
                points,
                on_event=print_event,
            )

            total_vectors += len(vectors)
            completed_batches = batch_number

            progress = int(
                completed_batches / total_batches * 100
            )

            update_document(
                document_id,
                total_vectors=total_vectors,
                completed_batches=completed_batches,
                progress=progress,
            )

            print_event(
                RAGEvent(
                    type=EventType.BATCH,
                    message=(
                        f"Completed batch "
                        f"{batch_number}/{total_batches}."
                    ),
                )
            )

        update_document(
            document_id,
            status="completed",
            stage="completed",
            progress=100,
            total_items=len(documents),
            total_vectors=total_vectors,
            total_batches=total_batches,
            completed_batches=completed_batches,
            error="",
        )

        update_document(
            document_id,
            completed_at=utc_now(),
        )

        print_event(
            RAGEvent(
                type=EventType.DONE,
                message="Indexing completed successfully.",
            )
        )

    except Exception as exc:
        cleanup_error = None

        if vector_store is not None:
            try:
                vector_store.delete_document(document_id)
            except Exception as cleanup_exc:
                cleanup_error = type(cleanup_exc).__name__

        message = (
            f"Indexing failed: {type(exc).__name__}: {str(exc)[:500]}"
        )

        if cleanup_error:
            message += (
                f" | Partial-vector cleanup failed: {cleanup_error}"
            )

        update_document(
            document_id,
            status="failed",
            stage="failed",
            error=message,
        )

        print(f"Failed to index document {document_id}: {message}")

        raise



def mark_indexing_failed(job, connection, exc_type, exc_value, traceback):
    document_id = job.args[0] if job.args else None

    if not document_id:
        return

    cleanup_error = None
    
    try:
        vector_store = VectorStoreFactory.get_store()
        vector_store.delete_document(document_id)
    except Exception as cleanup_exc:
        cleanup_error = str(cleanup_exc)[:300]

    error_message = (
        f"Worker execution failed: "
        f"{exc_type.__name__}: {str(exc_value)[:500]}"
    )

    if cleanup_error:
        error_message += (
            f" | Partial-vector cleanup failed: {cleanup_error}"
        )

    update_document(
        document_id,
        status="failed",
        stage="failed",
        error=error_message,
    )
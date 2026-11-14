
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


def index_document(
    document_id: str,
    file_path: str,
    original_filename: str,
) -> None:

    try:
        extension = Path(original_filename).suffix.lower()
        is_json = extension == ".json"

        # Load dataset/document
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

        print_event(
            RAGEvent(
                type=EventType.LOADER,
                message=f"Loaded {len(documents)} records/pages.",
            )
        )

        # JSON: preserve each object as one document.
        # Other formats: retain the existing chunking pipeline.
        if not is_json:
            documents = DocumentChunker().split(
                documents,
                on_event=print_event,
            )

        if not documents:
            raise ValueError("No indexable documents were generated.")

        # Attach ingestion metadata
        for index, document in enumerate(documents):

            document.metadata.update(
                {
                    "document_id": document_id,
                    "file_name": original_filename,
                    "storage_path": file_path,
                    "file_type": extension,
                }
            )

            if not is_json:
                document.metadata["chunk_index"] = index

        # Initialize services
        embedding_provider = EmbeddingFactory.get_provider()
        point_builder = PointBuilderFactory.get_builder()
        vector_store = VectorStoreFactory.get_store()
        batcher = BatcherFactory.get_batcher()

        vector_store.create_collection()

        batch_size = settings.EMBEDDING_BATCH_SIZE
        total_batches = ceil(len(documents) / batch_size)

        item_name = "records" if is_json else "chunks"

        print_event(
            RAGEvent(
                type=EventType.BATCH,
                message=(
                    f"Processing {len(documents)} {item_name} "
                    f"in {total_batches} batches."
                ),
            )
        )

        total_vectors = 0

        # Process batches
        for batch_number, document_batch in enumerate(
            batcher.batch(documents, batch_size),
            start=1,
        ):

            print_event(
                RAGEvent(
                    type=EventType.BATCH,
                    message=(
                        f"Starting batch {batch_number}/{total_batches} "
                        f"({len(document_batch)} {item_name})."
                    ),
                )
            )

            print_event(
                RAGEvent(
                    type=EventType.EMBEDDING,
                    message="Generating embeddings...",
                )
            )

            texts = [
                document.page_content
                for document in document_batch
            ]

            vectors = embedding_provider.embed_documents(texts)

            if len(vectors) != len(document_batch):
                raise RuntimeError(
                    "Embedding count does not match document count."
                )

            total_vectors += len(vectors)

            print_event(
                RAGEvent(
                    type=EventType.EMBEDDING,
                    message=f"Generated {len(vectors)} embeddings.",
                )
            )

            points = point_builder.build(
                document_batch,
                vectors,
            )

            vector_store.upsert(
                points,
                on_event=print_event,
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

        print_event(
            RAGEvent(
                type=EventType.BATCH,
                message="All batches processed.",
            )
        )

        print_event(
            RAGEvent(
                type=EventType.DONE,
                message="Indexing completed successfully.",
            )
        )

        print("=" * 60)
        print("Indexing Completed")
        print(f"Document ID : {document_id}")
        print(f"File        : {original_filename}")
        print(f"File Type   : {extension}")
        print(f"Items       : {len(documents)}")
        print(f"Vectors     : {total_vectors}")
        print(f"Batches     : {total_batches}")
        print("Stored successfully in Qdrant.")
        print("=" * 60)

    except Exception as e:
        print(f"Failed to index document {document_id}: {e}")
        raise

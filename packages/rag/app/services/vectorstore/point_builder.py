
from hashlib import sha256
from uuid import NAMESPACE_URL, uuid5

from langchain_core.documents import Document
from qdrant_client.models import PointStruct


class PointBuilder:

    def build(
        self,
        chunks: list[Document],
        vectors: list[list[float]],
    ) -> list[PointStruct]:

        if len(chunks) != len(vectors):
            raise ValueError(
                "Number of documents and embeddings must match."
            )

        points: list[PointStruct] = []

        for index, (document, vector) in enumerate(
            zip(chunks, vectors)
        ):
            metadata = dict(document.metadata)

            document_id = metadata.get("document_id")

            if not document_id:
                raise ValueError(
                    "Every indexed chunk must have a document_id."
                )

            record_id = metadata.get("record_id")

            if record_id:
                identity = f"{document_id}:record:{record_id}"
            else:
                content_hash = sha256(
                    document.page_content.encode("utf-8")
                ).hexdigest()

                chunk_index = metadata.get("chunk_index", index)

                identity = (
                    f"{document_id}:chunk:{chunk_index}:{content_hash}"
                )

            point_id = str(
                uuid5(NAMESPACE_URL, identity)
            )

            points.append(
                PointStruct(
                    id=point_id,
                    vector=vector,
                    payload={
                        "text": document.page_content,
                        **metadata,
                    },
                )
            )

        return points

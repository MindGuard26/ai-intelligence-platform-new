
from uuid import NAMESPACE_URL, uuid4, uuid5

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

        for document, vector in zip(chunks, vectors):
            metadata = dict(document.metadata)

            record_id = metadata.get("record_id")
            source = metadata.get("source", "")

            if record_id:
                point_id = str(
                    uuid5(
                        NAMESPACE_URL,
                        f"{source}:{record_id}",
                    )
                )
            else:
                point_id = str(uuid4())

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

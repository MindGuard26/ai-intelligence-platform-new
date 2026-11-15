from typing import Any

from app.services.retrieval.factory import RetrieverFactory


class RetrievalService:

    def __init__(self) -> None:
        self.retriever = RetrieverFactory.get_retriever()

    def search(
        self,
        query: str,
        top_k: int = 10,
        score_threshold: float | None = None,
    ) -> list[dict[str, Any]]:

        if not query.strip():
            raise ValueError("Query cannot be empty.")

        if not 1 <= top_k <= 100:
            raise ValueError("top_k must be between 1 and 100.")

        results = self.retriever.retrieve(
            query=query,
            limit=top_k,
        )

        records = []

        for document, score in results:
            if (
                score_threshold is not None
                and score < score_threshold
            ):
                continue

            metadata = document.metadata or {}

            records.append({
                "record_id": metadata.get("record_id"),
                "text": document.page_content,
                "similarity_score": float(score),
                "verdict": metadata.get("verdict"),
                "topic": metadata.get("topic"),
                "source": metadata.get("source"),
                "evidence": metadata.get("evidence"),
                "labels": metadata.get("labels", {}),
                "dataset_id": metadata.get("dataset_id"),
                "content_hash": metadata.get("content_hash"),
                "assessment": metadata.get("assessment"),
                "assessment_version": metadata.get(
                    "assessment_version"
                ),
                "is_verified": metadata.get("is_verified", False),
                "verified_at": metadata.get("verified_at"),
                "verified_by": metadata.get("verified_by"),
                "is_synthetic": metadata.get("is_synthetic", False),
                "assessment_expires_at": metadata.get(
                    "assessment_expires_at"
                ),
                "document_id": metadata.get("document_id"),
                "file_name": metadata.get("file_name"),
                "file_type": metadata.get("file_type"),
            })

        return records

import json
from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from app.services.loaders.base import BaseDocumentLoader


class JSONDatasetLoader(BaseDocumentLoader):

    REQUIRED_FIELDS = {
        "id",
        "text",
        "verdict",
        "topic",
        "source",
        "evidence",
        "labels",
    }

    REQUIRED_LABELS = {
        "misinformation",
        "disturbing",
        "fear_inducing",
    }

    OPTIONAL_METADATA_FIELDS = {
        "dataset_id",
        "content_hash",
        "assessment",
        "assessment_version",
        "is_verified",
        "verified_at",
        "verified_by",
        "is_synthetic",
        "assessment_expires_at",
    }

    def load(self, file_path: str) -> list[Document]:

        path = Path(file_path)

        with path.open("r", encoding="utf-8-sig") as file:
            records = json.load(file)

        if not isinstance(records, list):
            raise ValueError("Dataset JSON must contain a top-level array.")

        if not records:
            raise ValueError("Dataset JSON contains no records.")

        documents: list[Document] = []
        seen_ids: set[str] = set()

        for index, record in enumerate(records):

            if not isinstance(record, dict):
                raise ValueError(f"Record at index {index} must be an object.")

            missing = self.REQUIRED_FIELDS - record.keys()

            if missing:
                raise ValueError(
                    f"Record at index {index} is missing fields: {sorted(missing)}"
                )

            record_id = record["id"]
            text = record["text"]

            if not isinstance(record_id, str) or not record_id.strip():
                raise ValueError(f"Invalid id at record index {index}.")

            if record_id in seen_ids:
                raise ValueError(f"Duplicate record id: {record_id}")

            seen_ids.add(record_id)

            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"Record {record_id} has empty or invalid text.")

            verdict = record["verdict"]

            if verdict not in {"true", "false"}:
                raise ValueError(
                    f"Record {record_id} has invalid verdict: {verdict!r}"
                )

            for field in ("topic", "source", "evidence"):
                if (
                    not isinstance(record[field], str)
                    or not record[field].strip()
                ):
                    raise ValueError(
                        f"Record {record_id} has invalid field: {field}"
                    )

            labels: Any = record["labels"]

            if not isinstance(labels, dict):
                raise ValueError(f"Record {record_id}: labels must be an object.")

            missing_labels = self.REQUIRED_LABELS - labels.keys()

            if missing_labels:
                raise ValueError(
                    f"Record {record_id} is missing labels: {sorted(missing_labels)}"
                )

            for label_name in self.REQUIRED_LABELS:
                value = labels[label_name]

                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not 0.0 <= value <= 1.0
                ):
                    raise ValueError(
                        f"Record {record_id}: label {label_name} "
                        "must be a number between 0 and 1."
                    )

            metadata = {
                "record_id": record_id,
                "verdict": verdict,
                "topic": record["topic"],
                "source": record["source"],
                "evidence": record["evidence"],
                "labels": labels,
            }

            # Preserve optional metadata when supplied.
            metadata.update({
                key: record[key]
                for key in self.OPTIONAL_METADATA_FIELDS
                if key in record
            })

            documents.append(
                Document(
                    page_content=text.strip(),
                    metadata=metadata,
                )
            )

        return documents

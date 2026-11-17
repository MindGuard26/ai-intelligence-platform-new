
import httpx

from app.config.settings import settings
from app.schemas.evidence import (
    RAGRecord,
    RAGSearchResult,
)


class RAGUnavailableError(Exception):
    """Raised when the RAG service cannot be reached."""


class RAGResponseError(Exception):
    """Raised when the RAG service returns an invalid response."""


class RAGSearchAdapter:

    def __init__(self):
        self.base_url = settings.RAG_BASE_URL.rstrip("/")
        self.search_path = "/" + settings.RAG_SEARCH_PATH.lstrip("/")

    @staticmethod
    def normalize_response(
        data: dict | list,
        query: str,
    ) -> RAGSearchResult:

        if isinstance(data, list):
            raw_records = data
            status = "completed"

        elif isinstance(data, dict):

            if "results" in data:
                raw_records = data["results"]
                status = data.get("status", "completed")

            elif "records" in data:
                raw_records = data["records"]
                status = data.get("status", "completed")

            elif "text" in data:
                raw_records = [data]
                status = "completed"

            else:
                raise RAGResponseError(
                    "RAG response contains no results or records."
                )

        else:
            raise RAGResponseError(
                "RAG response must be a JSON object or array."
            )

        if not isinstance(raw_records, list):
            raise RAGResponseError(
                "RAG records must be a list."
            )

        if not isinstance(status, str) or not status.strip():
            raise RAGResponseError(
                "RAG response status must be a non-empty string."
            )

        records = []

        for index, item in enumerate(raw_records):

            if not isinstance(item, dict):
                raise RAGResponseError(
                    f"Invalid RAG record at index {index}."
                )

            try:
                record = RAGRecord.model_validate(item)

            except Exception as exc:
                raise RAGResponseError(
                    f"Invalid RAG record at index {index}."
                ) from exc

            records.append(record)

        return RAGSearchResult(
            query=query,
            records=records,
            status=status,
        )

    async def search(
        self,
        query: str,
    ) -> RAGSearchResult:

        query = query.strip()

        if not query:
            raise ValueError("RAG query cannot be empty.")

        if not settings.RAG_ENABLED:
            return RAGSearchResult(
                query=query,
                status="disabled",
                records=[],
            )

        if not settings.RAG_API_KEY:
            raise RAGUnavailableError(
                "RAG_API_KEY is required when RAG is enabled."
            )

        headers = {
            "Authorization": (
                "Bearer "
                + settings.RAG_API_KEY.get_secret_value()
            )
        }

        payload = {
            "query": query,
            "top_k": settings.RAG_TOP_K,
            "score_threshold": settings.RAG_MIN_SIMILARITY,
        }

        url = f"{self.base_url}{self.search_path}"

        try:
            async with httpx.AsyncClient(
                timeout=settings.RAG_TIMEOUT,
            ) as client:

                response = await client.post(
                    url,
                    json=payload,
                    headers=headers,
                )

                response.raise_for_status()

                try:
                    data = response.json()

                except ValueError as exc:
                    raise RAGResponseError(
                        "RAG returned invalid JSON."
                    ) from exc

                return self.normalize_response(
                    data=data,
                    query=query,
                )

        except RAGResponseError:
            raise

        except httpx.HTTPStatusError as exc:
            raise RAGUnavailableError(
                f"RAG returned HTTP {exc.response.status_code}."
            ) from exc

        except httpx.TimeoutException as exc:
            raise RAGUnavailableError(
                "RAG retrieval timed out."
            ) from exc

        except httpx.RequestError as exc:
            raise RAGUnavailableError(
                "RAG service could not be reached."
            ) from exc

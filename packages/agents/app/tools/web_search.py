import httpx

from app.config.settings import settings
from app.schemas.evidence import WebSearchResult


class WebSearchUnavailableError(Exception):
    pass


class WebSearchAdapter:

    API_URL = "https://api.tavily.com/search"

    async def search(
        self,
        query: str,
    ) -> list[WebSearchResult]:

        if not settings.WEB_SEARCH_ENABLED:
            return []

        if not settings.TAVILY_API_KEY:
            raise WebSearchUnavailableError(
                "TAVILY_API_KEY is not configured."
            )

        payload = {
            "api_key": settings.TAVILY_API_KEY.get_secret_value(),
            "query": query,
            "search_depth": "advanced",
            "max_results": settings.WEB_SEARCH_MAX_RESULTS,
            "include_answer": False,
            "include_raw_content": False,
        }

        try:
            async with httpx.AsyncClient(
                timeout=settings.WEB_SEARCH_TIMEOUT,
            ) as client:

                response = await client.post(
                    self.API_URL,
                    json=payload,
                )

                response.raise_for_status()

                data = response.json()

                return [
                    WebSearchResult(
                        title=item.get("title", ""),
                        url=item["url"],
                        content=item.get("content", ""),
                        published_at=item.get("published_date"),
                    )
                    for item in data.get("results", [])
                    if item.get("url")
                ]

        except (
            httpx.TimeoutException,
            httpx.ConnectError,
            httpx.HTTPStatusError,
            ValueError,
        ) as exc:

            raise WebSearchUnavailableError(
                f"Web search failed: {exc}"
            ) from exc
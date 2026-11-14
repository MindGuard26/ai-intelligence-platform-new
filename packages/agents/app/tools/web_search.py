import httpx

from app.config.settings import settings
from app.schemas.evidence import WebSearchResult


class WebSearchUnavailableError(Exception):
    pass


class WebSearchResponseError(Exception):
    pass


class WebSearchAdapter:

    API_URL = "https://api.tavily.com/search"

    async def search(
        self,
        query: str,
    ) -> list[WebSearchResult]:

        if not query.strip():
            raise ValueError("Web search query cannot be empty.")

        if not settings.WEB_SEARCH_ENABLED:
            return []

        if not settings.TAVILY_API_KEY:
            raise WebSearchUnavailableError(
                "TAVILY_API_KEY is not configured."
            )

        payload = {
            "api_key": settings.TAVILY_API_KEY.get_secret_value(),
            "query": query,
            "search_depth": settings.WEB_SEARCH_DEPTH,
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

                try:
                    data = response.json()
                except ValueError as exc:
                    raise WebSearchResponseError(
                        "Tavily returned invalid JSON."
                    ) from exc

                if not isinstance(data, dict):
                    raise WebSearchResponseError(
                        "Tavily response must be a JSON object."
                    )

                raw_results = data.get("results")

                if not isinstance(raw_results, list):
                    raise WebSearchResponseError(
                        "Tavily response does not contain a valid results list."
                    )

                results = []

                for index, item in enumerate(raw_results):

                    if not isinstance(item, dict):
                        continue

                    url = item.get("url")
                    title = item.get("title")
                    content = item.get("content")

                    if not isinstance(url, str) or not url.strip():
                        continue

                    if not isinstance(title, str):
                        title = ""

                    if not isinstance(content, str) or not content.strip():
                        continue

                    try:
                        results.append(
                            WebSearchResult(
                                title=title,
                                url=url,
                                content=content,
                                published_at=item.get("published_date"),
                            )
                        )
                    except Exception as exc:
                        raise WebSearchResponseError(
                            f"Invalid Tavily result at index {index}."
                        ) from exc

                return results

        except WebSearchResponseError:
            raise

        except httpx.HTTPStatusError as exc:
            raise WebSearchUnavailableError(
                f"Tavily returned HTTP {exc.response.status_code}."
            ) from exc

        except httpx.TimeoutException as exc:
            raise WebSearchUnavailableError(
                "Tavily search timed out."
            ) from exc

        except httpx.RequestError as exc:
            raise WebSearchUnavailableError(
                "Tavily service could not be reached."
            ) from exc
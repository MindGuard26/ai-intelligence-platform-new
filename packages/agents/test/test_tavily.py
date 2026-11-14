
import asyncio

from app.tools.web_search import WebSearchAdapter


async def main():
    adapter = WebSearchAdapter()

    results = await adapter.search(
        query="What is the latest official Python release?"
    )

    print(f"Total results: {len(results)}")

    for index, result in enumerate(results, start=1):
        print(f"\nResult {index}")
        print("Title:", result.title)
        print("URL:", result.url)
        print("Content:", result.content[:300])


if __name__ == "__main__":
    asyncio.run(main())


import asyncio

from app.config.settings import settings
from app.models.factory import create_chat_model


async def main():
    model = create_chat_model()

    response = await model.ainvoke(
        "Reply with exactly: GROQ_CONNECTION_SUCCESS"
    )

    print("Groq response:", response.content)


if __name__ == "__main__":
    asyncio.run(main())

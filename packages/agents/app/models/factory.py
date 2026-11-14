from langchain_openai import ChatOpenAI

from app.config.settings import settings


def create_chat_model() -> ChatOpenAI:
    provider = settings.MODEL_PROVIDER.lower()

    api_key = settings.API_KEY.get_secret_value().strip()

    if not api_key:
        raise ValueError("AGENT_API_KEY is not configured.")

    if provider == "groq":
        base_url = (
            settings.BASE_URL
            or "https://api.groq.com/openai/v1"
        )
    elif provider == "openai":
        base_url = settings.BASE_URL
    else:
        raise ValueError(
            f"Unsupported model provider: {provider}"
        )

    kwargs = {
        "model": settings.MODEL_NAME,
        "api_key": api_key,
        "temperature": settings.TEMPERATURE,
        "timeout": settings.REQUEST_TIMEOUT,
        "max_retries": settings.MAX_RETRIES,
        "max_tokens": settings.MAX_OUTPUT_TOKENS,
    }

    if base_url:
        kwargs["base_url"] = base_url

    return ChatOpenAI(**kwargs)
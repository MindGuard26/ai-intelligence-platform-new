from langchain_core.language_models.chat_models import BaseChatModel

from app.config.settings import settings


def create_chat_model() -> BaseChatModel:

    api_key = settings.API_KEY.get_secret_value()

    if not api_key:
        raise ValueError(
            "AGENT_API_KEY is required."
        )

    if settings.MODEL_PROVIDER == "groq":

        from langchain_groq import ChatGroq

        return ChatGroq(
            model=settings.MODEL_NAME,
            api_key=api_key,
            temperature=settings.TEMPERATURE,
            timeout=settings.REQUEST_TIMEOUT,
            max_retries=settings.MAX_RETRIES,
            max_tokens=settings.MAX_OUTPUT_TOKENS,
        )

    if settings.MODEL_PROVIDER == "openai":

        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.MODEL_NAME,
            api_key=api_key,
            base_url=settings.BASE_URL,
            temperature=settings.TEMPERATURE,
            timeout=settings.REQUEST_TIMEOUT,
            max_retries=settings.MAX_RETRIES,
            max_tokens=settings.MAX_OUTPUT_TOKENS,
        )

    raise ValueError(
        f"Unsupported model provider: {settings.MODEL_PROVIDER}"
    )
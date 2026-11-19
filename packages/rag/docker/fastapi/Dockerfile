FROM python:3.13-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./
COPY packages/rag/pyproject.toml packages/rag/pyproject.toml

ENV UV_HTTP_TIMEOUT=300
ENV UV_CONCURRENT_DOWNLOADS=2

RUN uv sync \
    --project packages/rag \
    --frozen \
    --no-install-workspace \
    --python 3.13

COPY packages/rag/app ./packages/rag/app

ENV PYTHONPATH=/app/packages/rag
ENV PYTHONUNBUFFERED=1

CMD ["uv", "run", "--project", "/app/packages/rag", "--no-sync", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
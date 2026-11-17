FROM python:3.13-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./
COPY packages/agents/pyproject.toml packages/agents/pyproject.toml
COPY packages/intelligence/pyproject.toml packages/intelligence/pyproject.toml

RUN uv sync \
    --project packages/agents \
    --frozen \
    --no-install-workspace \
    --python 3.13

COPY packages/agents/app ./app

ENV PYTHONUNBUFFERED=1

CMD ["uv", "run", "--project", "/app/packages/agents", "--no-sync", "uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8100"]
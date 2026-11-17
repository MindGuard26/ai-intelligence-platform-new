FROM python:3.13-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY . .

RUN uv sync \
    --project packages/agents \
    --frozen \
    --no-dev \
    --no-install-project

# The application is imported as app.api.main.
COPY packages/agents/app ./app

ENV PYTHONUNBUFFERED=1

CMD ["uv", "run", "--project", "packages/agents", "--no-sync", "uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8100"]
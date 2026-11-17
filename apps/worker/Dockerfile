FROM python:3.13-slim

WORKDIR /srv

RUN pip install --no-cache-dir uv

COPY . .

# Installs worker dependencies, including its workspace dependencies:
# platform-api and platform-intelligence.
RUN uv sync \
    --project apps/worker \
    --frozen \
    --no-dev \
    --no-install-project

ENV PYTHONPATH=/srv
ENV PYTHONUNBUFFERED=1

CMD ["uv", "run", "--project", "apps/worker", "--no-sync", "python", "-m", "apps.worker.worker"]
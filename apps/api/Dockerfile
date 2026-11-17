FROM python:3.13-slim

WORKDIR /srv

RUN pip install --no-cache-dir uv

# Copy the complete workspace so uv can resolve every workspace member.
COPY . .

# Install API dependencies from the root lockfile.
RUN uv sync \
    --project apps/api \
    --frozen \
    --no-dev \
    --no-install-project

ENV PYTHONPATH=/srv
ENV PYTHONUNBUFFERED=1

CMD ["uv", "run", "--project", "apps/api", "--no-sync", "uvicorn", "apps.api.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
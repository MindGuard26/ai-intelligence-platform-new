FROM python:3.13-slim
WORKDIR /srv
COPY requirements-platform.txt .
RUN pip install --no-cache-dir -r requirements-platform.txt
RUN pip install --no-cache-dir aiosmtplib
COPY apps/api ./apps/api
COPY apps/worker ./apps/worker
COPY packages/intelligence/src ./intelligence_src
ENV PYTHONPATH=/srv:/srv/packages/intelligence/src
ENV PYTHONUNBUFFERED=1
CMD ["python","-m","worker.worker"]

FROM python:3.13-slim
WORKDIR /srv
COPY requirements-platform.txt .
RUN pip install --no-cache-dir -r requirements-platform.txt
COPY apps/api ./app
ENV PYTHONPATH=/srv
ENV PYTHONUNBUFFERED=1
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]

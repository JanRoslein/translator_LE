# syntax=docker/dockerfile:1
#
# Translation app — Flask web + Celery worker image.
#
# Build:   docker build -t translator .
# Run web: docker run --rm -p 5000:5000 -e SECRET_KEY=... -e LLM_BASE_URL=http://host:1234/v1 translator
# Worker:  docker run --rm translator celery -A celery_config.celery_app worker -l INFO \
#              -Q text_translations,file_translations,document_processing
# Prefer docker-compose.yml which wires Redis + shared uploads + web + worker.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Minimal runtime tools (curl for the healthcheck). pymupdf / python-docx /
# Flask / Celery ship manylinux wheels, no system C build chain needed.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first for better layer caching.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Application source (CSS/JS already compiled; no Node build needed).
COPY . .

# Persistent directories (mount volumes here in production; shared between
# web + worker when running async tasks).
RUN mkdir -p /app/uploads /app/logs

# Run as a non-root user (Celery also refuses superuser workers).
RUN useradd --create-home --uid 1000 appuser \
    && chown -R appuser:appuser /app
USER appuser

ENV FLASK_ENV=production \
    FLASK_HOST=0.0.0.0 \
    FLASK_PORT=5000 \
    UPLOAD_FOLDER=/app/uploads \
    LOG_FOLDER=/app/logs \
    REDIS_URL=redis://redis:6379/0 \
    CELERY_BROKER_URL=redis://redis:6379/0 \
    CELERY_RESULT_BACKEND=redis://redis:6379/0 \
    LLM_BASE_URL=http://host.docker.internal:1234/v1 \
    LLM_MODEL=gemma4-27B-A4B

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:5000/health || exit 1

# Web server by default; override `command` for a Celery worker (see compose).
CMD ["gunicorn", "wsgi:app", \
     "--bind", "0.0.0.0:5000", \
     "--workers", "4", \
     "--worker-class", "gthread", \
     "--threads", "4", \
     "--timeout", "300"]

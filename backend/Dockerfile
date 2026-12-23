# RequirementsAI API — build from the backend/ directory:  docker build -t requirements-ai-api backend
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src \
    LOG_TO_FILE=false

WORKDIR /app

COPY requirements-prod.txt .
RUN pip install -r requirements-prod.txt

COPY src ./src
COPY scripts ./scripts
COPY seed ./seed
COPY init-db.sql ./init-db.sql

# Run as an unprivileged user.
RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app

WORKDIR /app/src
EXPOSE 8017

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8017\")}/', timeout=4)" || exit 1

# Hosts such as Railway set $PORT; fall back to 8017 locally. One worker keeps the number of database
# connections low on small hosted plans. --proxy-headers: the platform terminates TLS in front of the container.
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-8017} --proxy-headers --forwarded-allow-ips='*'"]

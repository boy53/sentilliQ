# Backend API / worker image for sentilliQ.
# Build from the repository root:
#   docker build -f docker/backend.Dockerfile -t sentilliq-backend .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/pyproject.toml backend/pyproject.toml
RUN python -m pip install --upgrade pip \
    && python -m pip install --extra-index-url https://download.pytorch.org/whl/cpu "./backend[nlp,redis]"

COPY shared/ shared/
COPY ai/ ai/
COPY backend/ backend/
COPY scripts/ scripts/
COPY model_artifacts/ model_artifacts/

RUN mkdir -p /app/storage/media

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/v1/health/live || exit 1

# --proxy-headers: the bundled nginx reverse proxy sets X-Forwarded-For;
# FORWARDED_ALLOW_IPS restricts which proxies are trusted (default "*" is
# acceptable only because nginx is the sole ingress in this stack).
CMD ["sh", "-c", "cd backend && python ../scripts/fetch_models.py && alembic upgrade head && PYTHONPATH=/app python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=${FORWARDED_ALLOW_IPS:-*} --no-access-log"]

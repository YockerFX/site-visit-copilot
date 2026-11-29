# Backend image for Cloud Run (FastAPI + uv). Secrets arrive as env vars from Secret Manager.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PORT=8080

# HACK: uv image tag floats within 0.9; the lockfile, not uv, pins the dependencies.
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv

WORKDIR /app
# dependencies first for layer caching
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# runtime data: app code, demo seed manifest (data_seed) and the visit fixtures it references (eval/visits)
COPY app ./app
COPY data_seed ./data_seed
COPY eval/visits ./eval/visits
RUN uv sync --frozen --no-dev

# non-root; /app/data/visits is a Cloud Storage volume in production
RUN useradd --create-home --uid 10001 svc \
    && mkdir -p /app/data/visits /app/cache \
    && chown -R svc:svc /app/data /app/cache
USER svc

EXPOSE 8080
CMD ["sh", "-c", "exec /app/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]

# ==============================================================================
# KAIVINAI — AUTHORITATIVE FASTAPI BACKEND MONOLITH (PRODUCTION)
# ==============================================================================
# Multi-stage container build for Render, Fly.io, or containerized PaaS.
# Runs as non-root user (appuser:10001), binds to platform-provided PORT,
# and exposes lightweight /health/live container health probe.
# ==============================================================================

# Stage 1: Build virtual environment with production dependencies
FROM python:3.11-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --no-cache-dir --upgrade pip setuptools wheel

COPY pyproject.toml README.md ./
RUN pip install --no-cache-dir .

# Stage 2: Minimal runtime image
FROM python:3.11-slim AS runner

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Dedicated non-root application user
RUN groupadd --system --gid 10001 appgroup && \
    useradd --system --uid 10001 --gid appgroup --create-home --home-dir /home/appuser appuser

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONPATH="/app"
ENV PYTHONUNBUFFERED="1"

# Copy backend source code, migrations, and alembic config
COPY app /app/app
COPY alembic /app/alembic
COPY alembic.ini /app/alembic.ini

# Ensure data directory for persistent file-backed vernacular glossary exists and is writable
RUN mkdir -p /app/app/data/glossary && \
    chown -R appuser:appgroup /app /home/appuser

USER appuser

# Render sets PORT dynamically (defaults to 8000 if unset)
EXPOSE 8000

# Container health probe validating liveness
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health/live || exit 1

# Start Uvicorn as PID 1 to receive UNIX signals for graceful shutdown
# Database migrations must be run deliberately via release commands, NEVER automatically on every web restart
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]

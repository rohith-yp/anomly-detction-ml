# syntax=docker/dockerfile:1.6
# ---------- builder ----------
FROM python:3.11-slim AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1

# Compile-time deps for opencv / decord / torch wheels.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
        g++ \
        git \
        wget \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /app/requirements.txt

# CPU-only torch keeps the image small enough for ECS Fargate.
RUN pip install --upgrade pip && \
    pip install --extra-index-url https://download.pytorch.org/whl/cpu \
        -r /app/requirements.txt


# ---------- runtime ----------
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIGIL_MODE=customer_local \
    FAST_BOOT=0 \
    UNIT_TEST=0 \
    PORT=5000

# FFmpeg + shared libs needed by OpenCV/decord at import time.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        libgl1 \
        libglib2.0-0 \
        libsm6 \
        libxext6 \
        libxrender1 \
        curl \
        ca-certificates \
        tini \
    && rm -rf /var/lib/apt/lists/*

# Bring in installed Python packages from the builder.
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

WORKDIR /app

# Copy only the app code we run in production.
COPY backend /app/backend
COPY alembic /app/alembic
COPY alembic.ini /app/alembic.ini
COPY scripts /app/scripts

# Ensure a non-root user owns runtime/media dirs.
RUN useradd --no-create-home --uid 1000 vigil && \
    mkdir -p /app/backend/media/uploads /app/backend/media/live /app/backend/media/incidents \
             /app/backend/models /app/runtime && \
    chown -R vigil:vigil /app

USER vigil

EXPOSE 5000

# Container-level health probe for ALB / ECS.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:${PORT}/api/health || exit 1

# tini gives us proper signal handling under Docker / ECS.
ENTRYPOINT ["/usr/bin/tini", "--"]

# Production server: gthread worker matches the app's async_mode="threading"
# SocketIO model — the SAME concurrency model used in local dev (socketio.run).
# Torch inference runs inline on a worker thread (it releases the GIL in its C
# extensions), and the extra threads keep SocketIO/health/dashboard requests
# responsive while a clip is scored. One worker is required because smoothing
# state is process-local (see backend/utils/smoothing.py); scale vertically with
# --threads, not --workers, until that state moves to Redis.
CMD ["sh", "-c", "alembic upgrade head && gunicorn backend.app:app \
        --worker-class gthread \
        --workers 1 \
        --threads 4 \
        --bind 0.0.0.0:${PORT} \
        --timeout 120 \
        --graceful-timeout 30 \
        --access-logfile - \
        --error-logfile -"]

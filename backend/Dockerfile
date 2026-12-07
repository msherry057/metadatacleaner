# Backend production Dockerfile for MetadataRemoverLab (FastAPI + ExifTool + pikepdf + defusedxml + c2pa)
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOST=0.0.0.0 \
    PORT=8000

# Install ExifTool (Perl Image::ExifTool) and CA certificates only; clean apt lists to minimize image size.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libimage-exiftool-perl \
        ca-certificates \
    && exiftool -ver \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir --default-timeout=300 --retries=10 -r requirements.txt

# Copy only application code (tests, .env, caches excluded via .dockerignore).
COPY app ./app

# Create non-root unprivileged runtime user.
RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --shell /usr/sbin/nologin --create-home appuser \
    && chown -R appuser:appgroup /app

USER appuser

EXPOSE 8000

# Use stdlib HTTP request against /ready so container healthcheck needs no extra curl binary.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=3).status == 200 else 1)"]

# Run single worker process to match process-local rate-limit, concurrency, and ephemeral download store semantics.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]

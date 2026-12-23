# FastAPI AI/geo engine. Internal service — never published to the host.
# Multi-stage build to keep the final image small (no gcc, no -dev headers).

# ---------- builder: compiles Python wheels against GDAL dev headers ----------
FROM python:3.12-slim AS builder

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential gdal-bin libgdal-dev \
 && rm -rf /var/lib/apt/lists/*

COPY services/ai-geo-engine/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# ---------- runtime: slim image, only what the app needs to run --------------
FROM python:3.12-slim AS base

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/install/bin:$PATH \
    PYTHONPATH=/install/lib/python3.12/site-packages

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      gdal-bin curl \
 && rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*

# Non-root runtime user
RUN groupadd --system app && useradd --system --gid app --home /app app

# Copy installed Python packages from the builder stage
COPY --from=builder /install /install

COPY services/ai-geo-engine/ ./
RUN chown -R app:app /app
USER app

EXPOSE 8000

HEALTHCHECK --interval=20s --timeout=5s --start-period=30s --retries=5 \
  CMD curl -fsS http://127.0.0.1:8000/health || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

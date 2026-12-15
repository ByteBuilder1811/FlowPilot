# syntax=docker/dockerfile:1.7
# ---- 1. Build the React SPA -------------------------------------------------
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. Build Python wheels --------------------------------------------------
FROM python:3.13-slim AS deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /w
COPY requirements.txt .
RUN pip wheel --wheel-dir /wheels -r requirements.txt

# ---- 3. Runtime: small, non-root, read-only-friendly -------------------------
FROM python:3.13-slim AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    FLOWPILOT_DATA_DIR=/data FLOWPILOT_LOG_FORMAT=json PORT=8000
# Patch OS packages published after the base image was built (Trivy gates the build on fixable HIGH/CRITICAL)
RUN apt-get update && apt-get -y upgrade && rm -rf /var/lib/apt/lists/*
RUN useradd --system --uid 10001 --home /app --shell /usr/sbin/nologin flowpilot \
 && mkdir -p /data && chown flowpilot /data
WORKDIR /app
COPY --from=deps /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels /wheels/* && rm -rf /wheels \
 # the app never needs a package manager at runtime; pip bundles its own msgpack/urllib3/setuptools copies that scanners flag
 && pip uninstall -y pip setuptools wheel 2>/dev/null; rm -rf /usr/local/lib/python3.13/site-packages/pip* /usr/local/lib/python3.13/site-packages/setuptools* /usr/local/bin/pip*
COPY alembic.ini ./
COPY backend ./backend
COPY --from=web /web/dist ./frontend/dist
USER flowpilot
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request as u; u.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','8000'), timeout=2)"
# API by default; the worker service overrides this with `python -m backend.worker`
CMD ["sh", "-c", "exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]

# syntax=docker/dockerfile:1

# ---- Frontend ---------------------------------------------------------------
FROM node:22-bookworm-slim AS client
WORKDIR /build/web/client
COPY web/client/package.json web/client/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/client/ ./
# Skip the catalog prebuild: the committed public/ytdlp-cli-catalog.json is used.
RUN npx vite build

# ---- Runtime ----------------------------------------------------------------
FROM python:3.12-slim AS runtime
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    YTDLP_DOWNLOAD_DIR=/data/downloads \
    PORT=8000

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY web/server/pyproject.toml /app/web/server/pyproject.toml
COPY web/server/app /app/web/server/app
COPY web/server/analytics /app/web/server/analytics
RUN pip install /app/web/server

COPY --from=client /build/web/client/dist /app/web/client/dist

RUN mkdir -p /data/downloads
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','8000'), timeout=4)"

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --app-dir /app/web/server"]

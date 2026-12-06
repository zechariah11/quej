# syntax=docker/dockerfile:1
# One image: the API, the background worker and the built web app, on one origin.

# ---- web app
FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# ---- Python dependencies
FROM python:3.13-slim AS deps
RUN pip install --no-cache-dir "uv==0.11.32"
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY server/pyproject.toml server/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY server/src ./src
RUN uv sync --locked --no-dev --no-editable

# ---- runtime
FROM python:3.13-slim
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin quej \
    && mkdir -p /data && chown quej:quej /data && chmod 700 /data
COPY --from=deps /app/.venv /app/.venv
COPY --from=web /web/dist /app/web
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    QUEJ_STATIC_DIR=/app/web \
    QUEJ_DATA_DIR=/data
USER quej
WORKDIR /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status != 200)"]
CMD ["sh", "-c", "quej migrate && exec quej serve --host 0.0.0.0 --port 8000"]

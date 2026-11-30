# --- UI build ---
FROM node:22-alpine AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci
COPY ui/ ./
RUN npm run build

# --- App ---
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# Install dependencies first so code changes don't invalidate this layer.
COPY pyproject.toml README.md ./
RUN mkdir -p src/sre && touch src/sre/__init__.py && pip install -e ".[infra]"

COPY src/ src/
COPY evals/ evals/
COPY knowledge/ knowledge/
COPY --from=ui /ui/dist ui/dist

RUN useradd --create-home --uid 10001 sre && mkdir -p data/audit && chown -R sre data
USER sre

# PORT is set by hosting platforms such as Render; defaults to 8000 locally.
ENV PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://localhost:{os.environ[\"PORT\"]}/healthz')"
CMD ["sh", "-c", "exec uvicorn sre.api.app:app --host 0.0.0.0 --port ${PORT}"]

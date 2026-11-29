# birdcam: FastAPI backend + built frontend + TFLite models in one image
FROM node:22-alpine AS front
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen --no-dev --extra ml --no-install-project
COPY backend/app ./app
COPY backend/models ./models
COPY --from=front /src/frontend/dist /app/frontend/dist

# local time matters: the journal groups observations by local day (override TZ at runtime)
ENV TZ=UTC \
    PATH=/app/.venv/bin:$PATH \
    BIRDCAM_DATA_DIR=/data \
    BIRDCAM_MODELS_DIR=/app/backend/models \
    BIRDCAM_FRONTEND_DIST=/app/frontend/dist
EXPOSE 8077
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8077/api/system', timeout=4)"
CMD ["uvicorn", "app.main:app_factory", "--factory", "--host", "0.0.0.0", "--port", "8077", "--proxy-headers"]

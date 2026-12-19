# Build the frontend first; only its dist/ makes it into the runtime image.
FROM node:22-alpine AS frontend

WORKDIR /build

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend ./
RUN npm run build


FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/usr/local \
    OUTPUT_DIR=/data/output \
    FRONTEND_DIR=/app/static

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Dependencies first so edits to the source don't invalidate the layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY magazine_scraper ./magazine_scraper
COPY --from=frontend /build/dist ./static

VOLUME ["/data"]
EXPOSE 8000

CMD ["uvicorn", "magazine_scraper.server:app", "--host", "0.0.0.0", "--port", "8000"]

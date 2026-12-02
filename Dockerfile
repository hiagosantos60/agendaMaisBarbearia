# Stage 1: Build do Frontend React + Vite + Tailwind
FROM node:22-alpine AS frontend-builder
WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# Stage 2: Somente a API (usado no Cloud Run; o frontend fica no Firebase Hosting)
#   docker build --target api -t agenda-api .
FROM python:3.12-slim AS api
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY backend/pyproject.toml ./
COPY backend/app ./app
COPY backend/alembic.ini ./alembic.ini
COPY backend/alembic ./alembic

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir .

COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh && useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]

# Stage 3 (padrao): API + SPA compilado no mesmo container (docker compose / VPS)
FROM api AS runtime
ENV STATIC_DIR=/app/static
COPY --from=frontend-builder /frontend/dist /app/static

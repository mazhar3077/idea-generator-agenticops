FROM python:3.12.8-slim AS build
WORKDIR /app
COPY requirements-core.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements-core.txt

FROM python:3.12.8-slim
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY schemas/ ./schemas/
COPY services/__init__.py ./services/__init__.py
COPY services/profile_cache/ ./services/profile_cache/
COPY jobs/migrations/ ./jobs/migrations/
USER app
CMD ["alembic", "-c", "jobs/migrations/alembic.ini", "upgrade", "head"]

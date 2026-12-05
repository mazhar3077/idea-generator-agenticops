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
RUN mkdir -p /app/data && chown -R app:app /app/data
USER app
EXPOSE 8000
CMD ["uvicorn", "services.profile_cache.src.main:app", "--host", "0.0.0.0", "--port", "8000"]

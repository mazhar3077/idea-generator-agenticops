FROM python:3.12.8-slim AS build
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu --prefix=/install -r requirements.txt

FROM python:3.12.8-slim
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
RUN addgroup --system app && adduser --system --ingroup app app
WORKDIR /app
COPY --from=build /install /usr/local
COPY schemas /app/schemas
COPY services/__init__.py /app/services/__init__.py
COPY services/profile_cache /app/services/profile_cache
COPY services/tool_layer /app/services/tool_layer
COPY services/scouts /app/services/scouts
COPY services/knowledge_base /app/services/knowledge_base
COPY jobs/ingestion /app/jobs/ingestion
RUN chown -R app:app /app
USER app
CMD ["python", "-m", "jobs.ingestion.src.pipeline"]

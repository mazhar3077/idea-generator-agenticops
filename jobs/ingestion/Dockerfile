FROM python:3.12-slim AS builder
WORKDIR /build
RUN apt-get update && apt-get install -y --no-install-recommends gcc && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt

FROM python:3.12-slim
WORKDIR /app
RUN addgroup --system app && adduser --system --ingroup app app
COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels /wheels/* && rm -rf /wheels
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

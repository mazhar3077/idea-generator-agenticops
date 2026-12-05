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
COPY config /app/config
COPY rubrics /app/rubrics
COPY prompts /app/prompts
COPY services/__init__.py /app/services/__init__.py
COPY services/profile_cache /app/services/profile_cache
COPY services/tool_layer /app/services/tool_layer
COPY services/critic /app/services/critic
COPY services/validators /app/services/validators
COPY services/verdict_engine /app/services/verdict_engine
COPY services/niche_analyst /app/services/niche_analyst
COPY services/knowledge_base /app/services/knowledge_base
COPY services/agenticops /app/services/agenticops
RUN chown -R app:app /app
USER app
EXPOSE 8000
CMD ["uvicorn", "services.agenticops.src.main:app", "--host", "0.0.0.0", "--port", "8000"]

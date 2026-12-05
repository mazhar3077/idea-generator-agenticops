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
COPY services /app/services
COPY jobs/evaluation /app/jobs/evaluation
RUN chown -R app:app /app
USER app
CMD ["python", "-m", "jobs.evaluation.src.run_eval"]

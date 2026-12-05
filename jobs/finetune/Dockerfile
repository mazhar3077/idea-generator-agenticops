FROM python:3.12.8-slim AS build
WORKDIR /app
COPY requirements-core.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements-core.txt

FROM python:3.12.8-slim
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
RUN addgroup --system app && adduser --system --ingroup app app
WORKDIR /app
COPY --from=build /install /usr/local
COPY schemas /app/schemas
COPY config /app/config
COPY rubrics /app/rubrics
COPY prompts /app/prompts
COPY services /app/services
COPY jobs/finetune /app/jobs/finetune
RUN chown -R app:app /app
USER app
CMD ["python", "-m", "jobs.finetune.validate_dataset"]

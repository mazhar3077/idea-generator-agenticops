FROM python:3.12.8-slim AS build
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu --prefix=/install -r requirements.txt

FROM python:3.12.8-slim
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY schemas/ ./schemas/
COPY config/ ./config/
COPY rubrics/ ./rubrics/
COPY prompts/ ./prompts/
COPY services/ ./services/
RUN mkdir -p /app/data/traces && chown -R app:app /app/data
USER app
EXPOSE 8000
CMD ["uvicorn", "services.orchestrator.src.main:app", "--host", "0.0.0.0", "--port", "8000"]

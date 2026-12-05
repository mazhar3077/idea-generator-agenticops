FROM python:3.12-slim AS build
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY schemas/ ./schemas/
COPY config/ ./config/
COPY rubrics/ ./rubrics/
COPY prompts/ ./prompts/
COPY services/ ./services/
USER app
EXPOSE 8000
CMD ["uvicorn", "services.orchestrator.src.main:app", "--host", "0.0.0.0", "--port", "8000"]

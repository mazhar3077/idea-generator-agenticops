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
COPY services/__init__.py /app/services/__init__.py
COPY services/scoring_model /app/services/scoring_model
RUN chown -R app:app /app
USER app
EXPOSE 8000
CMD ["uvicorn", "services.scoring_model.src.main:app", "--host", "0.0.0.0", "--port", "8000"]

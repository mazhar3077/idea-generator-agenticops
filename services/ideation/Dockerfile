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
COPY config /app/config
COPY services/__init__.py /app/services/__init__.py
COPY services/verdict_engine /app/services/verdict_engine
COPY services/tool_layer /app/services/tool_layer
COPY services/knowledge_base /app/services/knowledge_base
COPY services/niche_analyst /app/services/niche_analyst
COPY services/critic /app/services/critic
COPY services/ideation /app/services/ideation
RUN chown -R app:app /app
USER app
EXPOSE 8000
CMD ["uvicorn", "services.ideation.src.main:app", "--host", "0.0.0.0", "--port", "8000"]

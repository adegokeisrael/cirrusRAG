# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CIRRUS_ROOT=/app

WORKDIR /app

# Optional extras, e.g. --build-arg EXTRAS="parsers,qdrant,opensearch,postgres,embeddings,otel"
ARG EXTRAS="parsers,qdrant,opensearch,postgres"

COPY pyproject.toml README.md LICENSE ./
COPY cirrus ./cirrus
COPY evaluation ./evaluation
RUN pip install ".[${EXTRAS}]"

COPY configs ./configs
COPY apps ./apps

RUN useradd --create-home --uid 10001 cirrus && mkdir -p /app/data && chown -R cirrus /app/data
USER cirrus

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"

CMD ["uvicorn", "cirrus.api.app:app_factory", "--factory", "--host", "0.0.0.0", "--port", "8000"]

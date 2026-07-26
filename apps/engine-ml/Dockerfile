FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY apps/engine-ml/pyproject.toml /app/apps/engine-ml/pyproject.toml
COPY apps/engine-ml/src /app/apps/engine-ml/src
COPY ml /app/ml

RUN pip install --no-cache-dir /app/apps/engine-ml

WORKDIR /app/apps/engine-ml

EXPOSE 8082 9092

CMD ["python", "-m", "tradingbot_engine_ml.main"]

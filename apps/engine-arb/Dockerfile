FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY apps/engine-arb/pyproject.toml /app/apps/engine-arb/pyproject.toml
COPY apps/engine-arb/src /app/apps/engine-arb/src

RUN pip install --no-cache-dir /app/apps/engine-arb

WORKDIR /app/apps/engine-arb

EXPOSE 9093

CMD ["python", "-m", "tradingbot_engine_arb.main"]

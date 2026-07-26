FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY apps/aggregator/pyproject.toml /app/apps/aggregator/pyproject.toml
COPY apps/aggregator/src /app/apps/aggregator/src

RUN pip install --no-cache-dir /app/apps/aggregator

WORKDIR /app/apps/aggregator

EXPOSE 9095

CMD ["python", "-m", "tradingbot_aggregator.main"]

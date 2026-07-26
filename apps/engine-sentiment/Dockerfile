FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY apps/engine-sentiment/pyproject.toml /app/apps/engine-sentiment/pyproject.toml
COPY apps/engine-sentiment/src /app/apps/engine-sentiment/src

RUN pip install --no-cache-dir /app/apps/engine-sentiment

WORKDIR /app/apps/engine-sentiment

EXPOSE 9094

CMD ["python", "-m", "tradingbot_engine_sentiment.main"]

FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential gcc \
    && rm -rf /var/lib/apt/lists/*

COPY apps/ingestor/pyproject.toml apps/ingestor/README.md ./apps/ingestor/
COPY apps/ingestor/src ./apps/ingestor/src
COPY packages/db/python ./packages/db/python

RUN python -m pip install --upgrade pip \
    && python -m pip wheel --wheel-dir /wheels ./packages/db/python ./apps/ingestor

FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN useradd --create-home --shell /usr/sbin/nologin ingestor

COPY --from=builder /wheels /wheels
RUN python -m pip install --no-cache-dir /wheels/*.whl \
    && rm -rf /wheels

USER ingestor

EXPOSE 9090

CMD ["python", "-m", "tradingbot_ingestor.main"]

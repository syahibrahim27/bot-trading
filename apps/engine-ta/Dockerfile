FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential gcc \
    && rm -rf /var/lib/apt/lists/*

COPY apps/engine-ta/pyproject.toml ./apps/engine-ta/
COPY apps/engine-ta/src ./apps/engine-ta/src
COPY packages/db/python ./packages/db/python

RUN python -m pip install --upgrade pip \
    && python -m pip wheel --wheel-dir /wheels ./packages/db/python ./apps/engine-ta

FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN useradd --create-home --shell /usr/sbin/nologin engine

COPY --from=builder /wheels /wheels
RUN python -m pip install --no-cache-dir /wheels/*.whl \
    && rm -rf /wheels

USER engine

EXPOSE 9091

CMD ["python", "-m", "tradingbot_engine_ta.main"]

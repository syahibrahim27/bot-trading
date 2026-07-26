from __future__ import annotations

import asyncio
import signal
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pandas as pd
import structlog
import uvicorn
from fastapi import FastAPI
from prometheus_client import start_http_server
from redis.asyncio import Redis

from tradingbot_engine_ml.config import EngineMLConfig
from tradingbot_engine_ml.consumer import CandleConsumer
from tradingbot_engine_ml.inference import InferenceEngine
from tradingbot_engine_ml.observability import MODEL_STALENESS_DAYS, configure_logging
from tradingbot_engine_ml.publisher import PredictionPublisher
from tradingbot_engine_ml.repository import CandleRepository, candles_to_frame
from tradingbot_engine_ml.schemas import PredictionRequest
from tradingbot_engine_ml.state import MarketKey, RollingWindowStore

logger = structlog.get_logger(__name__)


def create_app(inference: InferenceEngine) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        inference.reload_model()
        yield

    app = FastAPI(title="Trading Bot ML Engine", version="0.1.0", lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/reload-model")
    async def reload_model() -> dict[str, str]:
        model = inference.reload_model()
        return {"status": "ok", "version": f"v{model.metadata.version}"}

    @app.post("/predict")
    async def predict(request: PredictionRequest) -> dict[str, object]:
        frame = candles_to_frame(request.candles)
        prediction = inference.predict(
            frame,
            exchange=request.exchange,
            symbol=request.symbol,
            timeframe=request.timeframe,
        )
        return prediction.model_dump(mode="json")

    return app


async def reload_strategy_config(
    repository: CandleRepository,
    config: EngineMLConfig,
    interval_seconds: float,
    stop_event: asyncio.Event,
) -> None:
    while not stop_event.is_set():
        try:
            settings = await repository.load_ml_strategy_config()
            if settings is not None:
                risk_params = settings.get("risk_params") or {}
                if isinstance(risk_params, dict) and "ml_confidence_threshold" in risk_params:
                    config.confidence_threshold = float(risk_params["ml_confidence_threshold"])
                else:
                    config.confidence_threshold = float(settings["threshold_buy"])
                logger.info(
                    "ml_strategy_config_reloaded",
                    confidence_threshold=config.confidence_threshold,
                )
        except Exception as exc:
            logger.warning("ml_strategy_config_reload_failed", error=str(exc))
        await asyncio.sleep(interval_seconds)


async def bootstrap_state(
    repository: CandleRepository,
    store: RollingWindowStore,
    key: MarketKey,
    limit: int,
) -> None:
    candles = await repository.load_recent(key.exchange, key.symbol, key.timeframe, limit)
    store.load(key, candles)
    logger.info(
        "ml_state_bootstrapped",
        exchange=key.exchange,
        symbol=key.symbol,
        timeframe=key.timeframe,
        rows=len(candles),
    )


async def serve_api(app: FastAPI, config: EngineMLConfig, stop_event: asyncio.Event) -> None:
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host=config.api_host,
            port=config.api_port,
            log_level=config.log_level.lower(),
        )
    )
    server_task = asyncio.create_task(server.serve(), name="uvicorn")
    await stop_event.wait()
    server.should_exit = True
    await server_task


def record_model_metric(inference: InferenceEngine) -> None:
    model = inference.model
    age_days = (pd.Timestamp.utcnow().to_pydatetime() - model.metadata.trained_at).total_seconds()
    age_days = max(age_days / 86_400, 0.0)
    MODEL_STALENESS_DAYS.labels(
        symbol=model.metadata.symbol,
        timeframe=model.metadata.timeframe,
        algo=model.metadata.algo,
        version=f"v{model.metadata.version}",
    ).set(age_days)


async def run() -> None:
    config = EngineMLConfig()
    configure_logging(config.log_level)
    start_http_server(config.metrics_port)
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:  # pragma: no cover
            signal.signal(sig, lambda *_: stop_event.set())

    repository = CandleRepository(config.database_url)
    publisher = PredictionPublisher.create(
        config.redis_url,
        config.database_url,
        config.signal_stream,
        config.signal_maxlen,
    )
    redis = Redis.from_url(config.redis_url, decode_responses=True)
    store = RollingWindowStore(config.rolling_window)
    inference = InferenceEngine(config)
    key = MarketKey(config.exchange, config.symbol.replace("/", "").upper(), config.timeframe)

    inference.reload_model()
    record_model_metric(inference)
    await bootstrap_state(repository, store, key, config.rolling_window)

    consumer = CandleConsumer(
        redis,
        config.consumer_group,
        config.consumer_name,
        store,
        inference,
        publisher.publish,
        config.block_ms,
        config.batch_count,
    )
    app = create_app(inference)
    tasks = [
        asyncio.create_task(consumer.run_key(key, stop_event), name=f"consumer:{key.redis_stream}"),
        asyncio.create_task(serve_api(app, config, stop_event), name="api"),
        asyncio.create_task(
            reload_strategy_config(
                repository,
                config,
                config.config_reload_seconds,
                stop_event,
            ),
            name="config-reload",
        ),
    ]
    logger.info("engine_ml_started", stream=key.redis_stream, api_port=config.api_port)
    try:
        await stop_event.wait()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await publisher.close()
        await redis.aclose()
        await repository.close()
        logger.info("engine_ml_stopped")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()

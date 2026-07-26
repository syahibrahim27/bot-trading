from __future__ import annotations

import asyncio
import signal
from collections.abc import Awaitable, Callable
from time import perf_counter

import httpx
import structlog
from prometheus_client import start_http_server
from redis.asyncio import Redis

from tradingbot_engine_sentiment.aggregator import RollingSentimentAggregator
from tradingbot_engine_sentiment.cache import DedupCache
from tradingbot_engine_sentiment.config import EngineSentimentConfig
from tradingbot_engine_sentiment.extractor import extract_symbols, load_asset_map
from tradingbot_engine_sentiment.observability import (
    ITEMS_FETCHED_TOTAL,
    ITEMS_SCORED_TOTAL,
    SOURCE_LATENCY_MS,
    configure_logging,
)
from tradingbot_engine_sentiment.publisher import SentimentPublisher
from tradingbot_engine_sentiment.schemas import NormalizedItem, ScoredItem, SourceName
from tradingbot_engine_sentiment.scorer import SentimentScorer, build_scorer
from tradingbot_engine_sentiment.sources.cryptopanic import CryptoPanicSource
from tradingbot_engine_sentiment.sources.reddit import RedditSource
from tradingbot_engine_sentiment.sources.rss import RssSource
from tradingbot_engine_sentiment.sources.twitter import TwitterSource

logger = structlog.get_logger(__name__)

FetchFn = Callable[[], Awaitable[list[NormalizedItem]]]


class SentimentProcessor:
    def __init__(
        self,
        config: EngineSentimentConfig,
        cache: DedupCache,
        scorer: SentimentScorer,
        aggregator: RollingSentimentAggregator,
        publisher: SentimentPublisher,
    ) -> None:
        self._config = config
        self._cache = cache
        self._scorer = scorer
        self._aggregator = aggregator
        self._publisher = publisher
        self._asset_map = load_asset_map(config.assets_csv)
        self._whitelist = {symbol.upper() for symbol in config.symbols}

    async def process(self, item: NormalizedItem) -> None:
        if not await self._cache.mark_new(item):
            return
        symbols = extract_symbols(
            f"{item.title} {item.body} {' '.join(item.raw_tickers)}",
            self._asset_map,
            self._whitelist,
        )
        if not symbols:
            return
        result = await self._scorer.score(item, symbols)
        scored = ScoredItem(
            item=item,
            symbols=symbols,
            label=result.label,
            score=result.score,
            confidence=result.confidence,
            rationale=result.rationale,
        )
        ITEMS_SCORED_TOTAL.labels(source=item.source).inc()
        for snapshot in self._aggregator.add(scored):
            signal = self._aggregator.to_signal(
                snapshot,
                min_items=self._config.publish_min_items,
                score_threshold=self._config.publish_score_threshold,
            )
            if signal is not None:
                await self._publisher.publish(signal)
                logger.info(
                    "sentiment_signal_emitted",
                    symbol=signal.symbol,
                    score=signal.sentiment_score,
                    side=signal.side,
                    items=signal.item_count,
                )


async def poll_source(
    source: SourceName,
    interval_seconds: float,
    fetch: FetchFn,
    processor: SentimentProcessor,
    stop_event: asyncio.Event,
) -> None:
    while not stop_event.is_set():
        start = perf_counter()
        try:
            items = await fetch()
            ITEMS_FETCHED_TOTAL.labels(source=source).inc(len(items))
            for item in items:
                await processor.process(item)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("sentiment_source_failed", source=source, error=str(exc))
        SOURCE_LATENCY_MS.labels(source=source).observe((perf_counter() - start) * 1000)
        await asyncio.sleep(interval_seconds)


async def run() -> None:
    config = EngineSentimentConfig()
    configure_logging(config.log_level)
    start_http_server(config.metrics_port)
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:  # pragma: no cover
            signal.signal(sig, lambda *_: stop_event.set())

    redis = Redis.from_url(config.redis_url, decode_responses=True)
    publisher = SentimentPublisher.create(
        config.redis_url,
        config.database_url,
        config.signal_stream,
        config.signal_maxlen,
        config.signal_timeframe,
    )
    processor = SentimentProcessor(
        config,
        DedupCache(redis, ttl_seconds=config.dedup_ttl_seconds),
        build_scorer(
            openai_api_key=config.openai_api_key,
            openai_model=config.openai_model,
            local_model_name=config.local_model_name,
            timeout_seconds=config.scoring_timeout_seconds,
        ),
        RollingSentimentAggregator(config.rolling_window_seconds),
        publisher,
    )
    timeout = httpx.Timeout(15)
    async with httpx.AsyncClient(timeout=timeout) as client:
        cryptopanic = CryptoPanicSource(config.cryptopanic_url, config.cryptopanic_token)
        twitter = TwitterSource(config.twitter_bearer_token, config.twitter_query)
        reddit = RedditSource(
            client_id=config.reddit_client_id,
            client_secret=config.reddit_client_secret,
            user_agent=config.reddit_user_agent,
            subreddit=config.reddit_subreddit,
        )
        tasks = [
            asyncio.create_task(
                poll_source(
                    "cryptopanic",
                    config.intervals.cryptopanic_seconds,
                    lambda: cryptopanic.fetch(client),
                    processor,
                    stop_event,
                )
            ),
            asyncio.create_task(
                poll_source(
                    "twitter",
                    config.intervals.twitter_seconds,
                    lambda: twitter.fetch(client),
                    processor,
                    stop_event,
                )
            ),
            asyncio.create_task(
                poll_source(
                    "reddit",
                    config.intervals.reddit_seconds,
                    reddit.fetch,
                    processor,
                    stop_event,
                )
            ),
        ]
        def make_rss_fetch(rss_source: RssSource) -> FetchFn:
            async def fetch_rss() -> list[NormalizedItem]:
                return await rss_source.fetch(client)

            return fetch_rss

        for source, url in config.rss_urls.items():
            rss_source = RssSource(source=source, url=url)  # type: ignore[arg-type]
            tasks.append(
                asyncio.create_task(
                    poll_source(
                        source,  # type: ignore[arg-type]
                        config.intervals.rss_seconds,
                        make_rss_fetch(rss_source),
                        processor,
                        stop_event,
                    )
                )
            )
        logger.info("engine_sentiment_started")
        try:
            await stop_event.wait()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await publisher.close()
            await redis.aclose()
            logger.info("engine_sentiment_stopped")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()

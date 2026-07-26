from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from tradingbot_engine_sentiment.schemas import TimeframeName


class SourceIntervals(BaseModel):
    cryptopanic_seconds: float = 60
    rss_seconds: float = 300
    reddit_seconds: float = 120
    twitter_seconds: float = 30


class EngineSentimentConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="ENGINE_SENTIMENT_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    database_url: str = "postgresql://trader:trader@localhost:5432/trading_bot?schema=public"
    redis_url: str = "redis://localhost:6379/0"
    signal_stream: str = "signal:sentiment"
    signal_maxlen: int = 10_000
    signal_timeframe: TimeframeName = "1h"
    metrics_port: int = 9094
    log_level: str = "INFO"
    assets_csv: Path | None = None
    symbols: list[str] = Field(
        default_factory=lambda: ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"]
    )
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    local_model_name: str = "ProsusAI/finbert"
    scoring_timeout_seconds: float = 20
    rolling_window_seconds: int = 3600
    dedup_ttl_seconds: int = 86_400
    publish_min_items: int = 1
    publish_score_threshold: float = 0.05
    cryptopanic_token: str | None = None
    cryptopanic_url: str = "https://cryptopanic.com/api/v1/posts/"
    rss_urls: dict[str, str] = Field(
        default_factory=lambda: {
            "coindesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
            "decrypt": "https://decrypt.co/feed",
        }
    )
    twitter_bearer_token: str | None = None
    twitter_query: str = "(bitcoin OR ethereum OR solana OR crypto) lang:en -is:retweet"
    reddit_client_id: str | None = None
    reddit_client_secret: str | None = None
    reddit_user_agent: str = "tradingbot-engine-sentiment/0.1"
    reddit_subreddit: str = "cryptocurrency"
    intervals: SourceIntervals = Field(default_factory=SourceIntervals)

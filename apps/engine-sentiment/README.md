# Engine Sentiment

Collects crypto news/social items, extracts traded symbols, scores sentiment, aggregates a rolling
1 hour score per symbol, publishes to `signal:sentiment`, and inserts `signals(strategy='sentiment')`.

Sources:

- CryptoPanic API
- CoinDesk RSS
- Decrypt RSS
- Twitter/X API v2 recent search, optional
- Reddit `r/cryptocurrency`, optional

If `OPENAI_API_KEY` or `ENGINE_SENTIMENT_OPENAI_API_KEY` is set, scoring uses OpenAI with
`ENGINE_SENTIMENT_OPENAI_MODEL` defaulting to `gpt-4o-mini`. Without an API key, the service uses
a deterministic local keyword fallback that is safe for tests and offline development.

```powershell
$env:ENGINE_SENTIMENT_DATABASE_URL="postgresql://trader:trader@localhost:55432/trading_bot?schema=public"
$env:ENGINE_SENTIMENT_REDIS_URL="redis://localhost:6380/0"
$env:OPENAI_API_KEY="..."
python -m tradingbot_engine_sentiment.main
```

Redis de-dup key: `seen:articles` with 24 hour TTL.

Metrics are exposed on `ENGINE_SENTIMENT_METRICS_PORT`, default `9094`.

from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from tradingbot_engine_sentiment.extractor import extract_raw_tickers
from tradingbot_engine_sentiment.schemas import NormalizedItem


class TwitterSource:
    def __init__(self, bearer_token: str | None, query: str) -> None:
        self._bearer_token = bearer_token
        self._query = query
        self._since_id: str | None = None

    async def fetch(self, client: httpx.AsyncClient) -> list[NormalizedItem]:
        if not self._bearer_token:
            return []
        params = {
            "query": self._query,
            "max_results": "25",
            "tweet.fields": "created_at,author_id",
        }
        if self._since_id:
            params["since_id"] = self._since_id
        response = await client.get(
            "https://api.twitter.com/2/tweets/search/recent",
            params=params,
            headers={"Authorization": f"Bearer {self._bearer_token}"},
        )
        response.raise_for_status()
        payload = response.json()
        data = payload.get("data", [])
        if not isinstance(data, list):
            return []
        items = [item for raw in data if (item := _parse_tweet(raw)) is not None]
        if items:
            self._since_id = max(item.id.removeprefix("twitter:") for item in items)
        return items


def _parse_tweet(raw: Any) -> NormalizedItem | None:
    if not isinstance(raw, dict):
        return None
    tweet_id = str(raw.get("id") or "")
    text = str(raw.get("text") or "").strip()
    created_at = str(raw.get("created_at") or "")
    if not tweet_id or not text or not created_at:
        return None
    return NormalizedItem(
        id=f"twitter:{tweet_id}",
        source="twitter",
        ts=datetime.fromisoformat(created_at.replace("Z", "+00:00")),
        title=text[:180],
        body=text,
        url=f"https://twitter.com/i/web/status/{tweet_id}",
        raw_tickers=extract_raw_tickers(text),
    )

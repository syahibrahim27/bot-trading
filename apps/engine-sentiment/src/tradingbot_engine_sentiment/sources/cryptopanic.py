from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from tradingbot_engine_sentiment.extractor import extract_raw_tickers
from tradingbot_engine_sentiment.schemas import NormalizedItem


class CryptoPanicSource:
    def __init__(self, url: str, token: str | None) -> None:
        self._url = url
        self._token = token

    async def fetch(self, client: httpx.AsyncClient) -> list[NormalizedItem]:
        if not self._token:
            return []
        response = await client.get(
            self._url,
            params={"auth_token": self._token, "kind": "news", "public": "true"},
        )
        response.raise_for_status()
        payload = response.json()
        results = payload.get("results", [])
        if not isinstance(results, list):
            return []
        return [item for raw in results if (item := _parse_item(raw)) is not None]


def _parse_item(raw: Any) -> NormalizedItem | None:
    if not isinstance(raw, dict):
        return None
    title = str(raw.get("title") or "").strip()
    url = str(raw.get("url") or "").strip()
    if not title or not url:
        return None
    published_at = raw.get("published_at") or raw.get("created_at")
    ts = datetime.fromisoformat(str(published_at).replace("Z", "+00:00"))
    currencies = raw.get("currencies") or []
    raw_tickers = [
        str(currency.get("code")).upper()
        for currency in currencies
        if isinstance(currency, dict) and currency.get("code")
    ]
    raw_tickers.extend(extract_raw_tickers(title))
    return NormalizedItem(
        id=f"cryptopanic:{raw.get('id') or url}",
        source="cryptopanic",
        ts=ts,
        title=title,
        body=str(raw.get("body") or ""),
        url=url,
        raw_tickers=sorted(set(raw_tickers)),
    )

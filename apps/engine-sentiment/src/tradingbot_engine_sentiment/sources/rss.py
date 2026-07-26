from __future__ import annotations

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import feedparser
import httpx

from tradingbot_engine_sentiment.extractor import extract_raw_tickers
from tradingbot_engine_sentiment.schemas import NormalizedItem, SourceName


class RssSource:
    def __init__(self, source: SourceName, url: str) -> None:
        self._source = source
        self._url = url

    async def fetch(self, client: httpx.AsyncClient) -> list[NormalizedItem]:
        response = await client.get(self._url)
        response.raise_for_status()
        parsed = feedparser.parse(response.text)
        return [item for entry in parsed.entries if (item := self._parse_entry(entry)) is not None]

    def _parse_entry(self, entry: Any) -> NormalizedItem | None:
        title = str(getattr(entry, "title", "") or "").strip()
        link = str(getattr(entry, "link", "") or "").strip()
        if not title or not link:
            return None
        summary = str(getattr(entry, "summary", "") or "")
        published = str(getattr(entry, "published", "") or getattr(entry, "updated", "") or "")
        ts = _parse_datetime(published)
        return NormalizedItem(
            id=f"{self._source}:{link}",
            source=self._source,
            ts=ts,
            title=title,
            body=summary,
            url=link,
            raw_tickers=extract_raw_tickers(f"{title} {summary}"),
        )


def _parse_datetime(value: str) -> datetime:
    if not value:
        return datetime.now(tz=UTC)
    parsed = parsedate_to_datetime(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)

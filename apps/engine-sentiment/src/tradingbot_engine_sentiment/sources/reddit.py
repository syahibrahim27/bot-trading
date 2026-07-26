from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from tradingbot_engine_sentiment.extractor import extract_raw_tickers
from tradingbot_engine_sentiment.schemas import NormalizedItem


class RedditSource:
    def __init__(
        self,
        *,
        client_id: str | None,
        client_secret: str | None,
        user_agent: str,
        subreddit: str,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._user_agent = user_agent
        self._subreddit = subreddit

    async def fetch(self) -> list[NormalizedItem]:
        if not self._client_id or not self._client_secret:
            return []
        return await asyncio.to_thread(self._fetch_sync)

    def _fetch_sync(self) -> list[NormalizedItem]:
        import praw

        reddit = praw.Reddit(
            client_id=self._client_id,
            client_secret=self._client_secret,
            user_agent=self._user_agent,
        )
        submissions = reddit.subreddit(self._subreddit).new(limit=25)
        return [item for raw in submissions if (item := _parse_submission(raw)) is not None]


def _parse_submission(raw: Any) -> NormalizedItem | None:
    title = str(getattr(raw, "title", "") or "").strip()
    permalink = str(getattr(raw, "permalink", "") or "")
    created = float(getattr(raw, "created_utc", 0.0) or 0.0)
    if not title or not permalink or created <= 0:
        return None
    body = str(getattr(raw, "selftext", "") or "")
    url = f"https://www.reddit.com{permalink}"
    return NormalizedItem(
        id=f"reddit:{getattr(raw, 'id', url)}",
        source="reddit",
        ts=datetime.fromtimestamp(created, tz=UTC),
        title=title,
        body=body,
        url=url,
        raw_tickers=extract_raw_tickers(f"{title} {body}"),
    )

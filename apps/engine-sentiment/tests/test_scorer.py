from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tradingbot_engine_sentiment.schemas import NormalizedItem
from tradingbot_engine_sentiment.scorer import LocalKeywordScorer, parse_scoring_json


def item(text: str) -> NormalizedItem:
    return NormalizedItem(
        id="x",
        source="coindesk",
        ts=datetime.now(tz=UTC),
        title=text,
        url="https://example.com/x",
    )


def test_parse_scoring_json_clamps_values() -> None:
    result = parse_scoring_json(
        '{"label":"bullish","score":2.5,"confidence":1.5,"rationale":"strong"}'
    )

    assert result.label == "bullish"
    assert result.score == 1.0
    assert result.confidence == 1.0


@pytest.mark.asyncio
async def test_local_keyword_scorer_scores_bullish_and_bearish() -> None:
    scorer = LocalKeywordScorer()

    bullish = await scorer.score(item("Bitcoin adoption and ETF approval spark rally"), ["BTCUSDT"])
    bearish = await scorer.score(item("Ethereum hack triggers selloff warning"), ["ETHUSDT"])

    assert bullish.label == "bullish"
    assert bullish.score > 0
    assert bearish.label == "bearish"
    assert bearish.score < 0

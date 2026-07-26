from __future__ import annotations

import json
import os
from typing import ClassVar, Protocol

from tradingbot_engine_sentiment.schemas import NormalizedItem, SentimentLabel

SYSTEM_PROMPT = """You score crypto market sentiment for trading.
Return only compact JSON with keys label, score, confidence, rationale.
label must be bullish, bearish, or neutral.
score must be a float from -1 to 1 where negative is bearish and positive is bullish.
confidence must be a float from 0 to 1.
Base the answer only on the provided text and avoid hype."""


class SentimentScorer(Protocol):
    async def score(self, item: NormalizedItem, symbols: list[str]) -> ScoringResult:
        raise NotImplementedError


class ScoringResult:
    def __init__(
        self,
        label: SentimentLabel,
        score: float,
        confidence: float,
        rationale: str,
    ) -> None:
        self.label = label
        self.score = max(-1.0, min(1.0, score))
        self.confidence = max(0.0, min(1.0, confidence))
        self.rationale = rationale


class OpenAISentimentScorer:
    def __init__(self, api_key: str, model: str, timeout_seconds: float = 20) -> None:
        from openai import AsyncOpenAI

        self._client = AsyncOpenAI(api_key=api_key, timeout=timeout_seconds)
        self._model = model

    async def score(self, item: NormalizedItem, symbols: list[str]) -> ScoringResult:
        response = await self._client.chat.completions.create(
            model=self._model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        f"Symbols: {', '.join(symbols)}\n"
                        f"Source: {item.source}\nTitle: {item.title}\nBody: {item.body[:4000]}"
                    ),
                },
            ],
        )
        content = response.choices[0].message.content or "{}"
        return parse_scoring_json(content)


class LocalKeywordScorer:
    POSITIVE: ClassVar[set[str]] = {
        "adoption",
        "approval",
        "approved",
        "breakout",
        "bull",
        "bullish",
        "growth",
        "partnership",
        "rally",
        "surge",
        "upgrade",
    }
    NEGATIVE: ClassVar[set[str]] = {
        "bear",
        "bearish",
        "ban",
        "crackdown",
        "exploit",
        "hack",
        "lawsuit",
        "liquidation",
        "plunge",
        "selloff",
        "slump",
        "warning",
    }

    def __init__(self, model_name: str = "ProsusAI/finbert") -> None:
        self._model_name = model_name

    async def score(self, item: NormalizedItem, symbols: list[str]) -> ScoringResult:
        text = item.text.lower()
        positive = sum(1 for word in self.POSITIVE if word in text)
        negative = sum(1 for word in self.NEGATIVE if word in text)
        raw = positive - negative
        if raw > 0:
            label: SentimentLabel = "bullish"
        elif raw < 0:
            label = "bearish"
        else:
            label = "neutral"
        score = max(-1.0, min(1.0, raw / 4))
        confidence = min(1.0, 0.35 + 0.15 * abs(raw))
        return ScoringResult(
            label=label,
            score=score,
            confidence=confidence,
            rationale=f"local_keyword_fallback:{self._model_name}",
        )


def build_scorer(
    *,
    openai_api_key: str | None,
    openai_model: str,
    local_model_name: str,
    timeout_seconds: float,
) -> SentimentScorer:
    api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
    if api_key:
        return OpenAISentimentScorer(api_key, openai_model, timeout_seconds)
    return LocalKeywordScorer(local_model_name)


def parse_scoring_json(content: str) -> ScoringResult:
    payload = json.loads(content)
    label = str(payload.get("label", "neutral")).lower()
    if label not in {"bullish", "bearish", "neutral"}:
        label = "neutral"
    return ScoringResult(
        label=label,  # type: ignore[arg-type]
        score=float(payload.get("score", 0.0)),
        confidence=float(payload.get("confidence", 0.0)),
        rationale=str(payload.get("rationale", "")),
    )

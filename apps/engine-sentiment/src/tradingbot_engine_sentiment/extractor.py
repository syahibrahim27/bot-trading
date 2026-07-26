from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

CASHTAG_RE = re.compile(r"(?<![A-Za-z0-9])\$([A-Z]{2,10})(?![A-Za-z0-9])")
UPPER_TICKER_RE = re.compile(r"\b([A-Z]{2,5})\b")

STOP_TICKERS = {
    "API",
    "CEO",
    "CFO",
    "ETF",
    "FBI",
    "SEC",
    "USA",
    "USD",
    "US",
    "AI",
}


@dataclass(frozen=True)
class AssetMap:
    ticker_to_symbol: dict[str, str]
    name_to_ticker: dict[str, str]

    @property
    def whitelist_symbols(self) -> set[str]:
        return set(self.ticker_to_symbol.values())


def load_asset_map(path: Path | None = None) -> AssetMap:
    if path is None:
        resource = files("tradingbot_engine_sentiment").joinpath("assets.csv")
        rows = resource.read_text(encoding="utf-8").splitlines()
    else:
        rows = path.read_text(encoding="utf-8").splitlines()
    ticker_to_symbol: dict[str, str] = {}
    name_to_ticker: dict[str, str] = {}
    for row in csv.DictReader(rows):
        ticker = row["ticker"].upper()
        ticker_to_symbol[ticker] = row["symbol"].upper()
        name_to_ticker[row["name"].lower()] = ticker
    return AssetMap(ticker_to_symbol=ticker_to_symbol, name_to_ticker=name_to_ticker)


def extract_symbols(text: str, asset_map: AssetMap, whitelist: set[str]) -> list[str]:
    tickers: set[str] = set()
    tickers.update(match.group(1).upper() for match in CASHTAG_RE.finditer(text))
    tickers.update(
        match.group(1).upper()
        for match in UPPER_TICKER_RE.finditer(text)
        if match.group(1).upper() not in STOP_TICKERS
    )
    lower_text = text.lower()
    for name, ticker in asset_map.name_to_ticker.items():
        if re.search(rf"\b{re.escape(name)}\b", lower_text):
            tickers.add(ticker)
    symbols = {
        asset_map.ticker_to_symbol[ticker]
        for ticker in tickers
        if ticker in asset_map.ticker_to_symbol
    }
    return sorted(symbol for symbol in symbols if symbol in whitelist)


def extract_raw_tickers(text: str) -> list[str]:
    tickers = {match.group(1).upper() for match in CASHTAG_RE.finditer(text)}
    tickers.update(
        match.group(1).upper()
        for match in UPPER_TICKER_RE.finditer(text)
        if match.group(1).upper() not in STOP_TICKERS
    )
    return sorted(tickers)

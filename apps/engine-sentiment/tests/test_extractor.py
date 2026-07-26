from __future__ import annotations

from tradingbot_engine_sentiment.extractor import AssetMap, extract_raw_tickers, extract_symbols


def asset_map() -> AssetMap:
    return AssetMap(
        ticker_to_symbol={"BTC": "BTCUSDT", "ETH": "ETHUSDT", "SOL": "SOLUSDT"},
        name_to_ticker={"bitcoin": "BTC", "ethereum": "ETH", "solana": "SOL"},
    )


def test_extract_symbols_from_cashtag_ticker_and_name() -> None:
    text = "Bitcoin rallies while $SOL outperforms ETH after ETF headlines"

    symbols = extract_symbols(text, asset_map(), {"BTCUSDT", "SOLUSDT"})

    assert symbols == ["BTCUSDT", "SOLUSDT"]


def test_extract_raw_tickers_filters_common_noise() -> None:
    assert extract_raw_tickers("SEC talks about $BTC and ETH ETF") == ["BTC", "ETH"]

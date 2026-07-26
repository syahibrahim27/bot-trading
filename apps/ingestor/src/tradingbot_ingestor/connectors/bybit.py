from __future__ import annotations

from tradingbot_ingestor.connectors.ccxt_base import CcxtProConnector, load_ccxt_pro_exchange


class BybitConnector(CcxtProConnector):
    exchange = "bybit"

    def __init__(self, testnet: bool) -> None:
        super().__init__(testnet=testnet, exchange_factory=load_ccxt_pro_exchange("bybit"))

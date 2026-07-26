from __future__ import annotations

from time import monotonic

from tradingbot_engine_arb.schemas import SignalKind


class CooldownGate:
    def __init__(self, seconds: float) -> None:
        self._seconds = seconds
        self._last_emit: dict[tuple[SignalKind, str], float] = {}

    def allow(self, kind: SignalKind, symbol: str) -> bool:
        key = (kind, symbol)
        now = monotonic()
        last = self._last_emit.get(key)
        if last is not None and now - last < self._seconds:
            return False
        self._last_emit[key] = now
        return True

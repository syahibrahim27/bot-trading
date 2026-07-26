from __future__ import annotations

import json
import urllib.request


url = "https://fapi.binance.com/fapi/v1/klines?symbol=XAUUSDT&interval=5m&limit=2"
with urllib.request.urlopen(url, timeout=20) as response:
    payload = json.loads(response.read().decode("utf-8"))
print(payload)

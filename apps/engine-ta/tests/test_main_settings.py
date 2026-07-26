from __future__ import annotations

from tradingbot_engine_ta.main import merge_hot_settings
from tradingbot_engine_ta.schemas import StrategySettings


def test_merge_hot_settings_preserves_runtime_profile_and_filter() -> None:
    current = StrategySettings(
        profile="fast_ma",
        threshold_buy=0.4,
        threshold_sell=-0.4,
        filter_mode="ema200_long_only",
    )
    hot = StrategySettings(threshold_buy=0.6, threshold_sell=-0.6)

    merged = merge_hot_settings(current, hot)

    assert merged.profile == "fast_ma"
    assert merged.filter_mode == "ema200_long_only"
    assert merged.threshold_buy == 0.6
    assert merged.threshold_sell == -0.6

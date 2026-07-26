from __future__ import annotations

from datetime import UTC, datetime

from tradingbot_backtester.cli import build_walk_forward_windows


def test_build_walk_forward_windows_rolls_train_to_next_test_start() -> None:
    windows = build_walk_forward_windows(
        datetime(2026, 1, 1, tzinfo=UTC),
        datetime(2026, 2, 15, tzinfo=UTC),
        train_days=20,
        test_days=10,
    )

    assert len(windows) == 2
    assert windows[0].train_start == datetime(2026, 1, 1, tzinfo=UTC)
    assert windows[0].train_end == datetime(2026, 1, 21, tzinfo=UTC)
    assert windows[0].test_start == datetime(2026, 1, 21, tzinfo=UTC)
    assert windows[0].test_end == datetime(2026, 1, 31, tzinfo=UTC)
    assert windows[1].train_start == windows[0].test_start
    assert windows[-1].test_end == datetime(2026, 2, 15, tzinfo=UTC)

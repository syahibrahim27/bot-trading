import { describe, expect, it } from "vitest";

import { escapeMarkdownV2 } from "../src/format/currency.js";
import { formatDailySummary } from "../src/handlers/dailySummary.js";
import { formatOrderFilled } from "../src/handlers/order.js";
import { formatPositionClosed } from "../src/handlers/position.js";

describe("MarkdownV2 formatters", () => {
  it("escapes MarkdownV2 special characters", () => {
    expect(escapeMarkdownV2("BTC_USDT (x) +1.2%!")).toMatchSnapshot();
  });

  it("formats order filled notifications", () => {
    expect(
      formatOrderFilled({
        symbol: "BTCUSDT",
        side: "buy",
        qty: 0.012,
        price: 64250,
        orderId: "abc"
      })
    ).toMatchSnapshot();
  });

  it("formats position closed notifications", () => {
    expect(
      formatPositionClosed({
        symbol: "BTCUSDT",
        side: "long",
        qty: 0.012,
        entry: 64250,
        exit: 65100,
        pnl: 10.2,
        pnlPct: 0.85,
        hold: "1h23m"
      })
    ).toMatchSnapshot();
  });

  it("formats daily summaries", () => {
    expect(
      formatDailySummary({
        date: "2026-06-26",
        trades: 12,
        wins: 8,
        losses: 4,
        pnl: 42.3,
        pnlPct: 1.24,
        fees: 3.1,
        maxDdPct: -0.8,
        openPositions: 2
      })
    ).toMatchSnapshot();
  });
});

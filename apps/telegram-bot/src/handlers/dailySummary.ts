import { z } from "zod";

import { escapeMarkdownV2, formatPercent, formatUsd, pnlEmoji, signedUsd } from "../format/currency.js";

export const dailySummarySchema = z
  .object({
    date: z.string(),
    trades: z.coerce.number().int().default(0),
    wins: z.coerce.number().int().default(0),
    losses: z.coerce.number().int().default(0),
    pnl: z.coerce.number().default(0),
    pnlPct: z.coerce.number().default(0),
    fees: z.coerce.number().default(0),
    maxDdPct: z.coerce.number().default(0),
    openPositions: z.coerce.number().int().default(0)
  })
  .passthrough();

export type DailySummaryPayload = z.infer<typeof dailySummarySchema>;

export function formatDailySummary(payload: DailySummaryPayload): string {
  const winRate = payload.trades === 0 ? 0 : (payload.wins / payload.trades) * 100;

  return [
    `📅 *Daily summary* ${escapeMarkdownV2(payload.date)}`,
    `Trades: ${payload.trades} \\(${payload.wins}W/${payload.losses}L, WR ${escapeMarkdownV2(formatPercent(winRate).replace("+", ""))}\\)`,
    `${pnlEmoji(payload.pnl)} PnL: ${escapeMarkdownV2(signedUsd(payload.pnl))} \\(${escapeMarkdownV2(formatPercent(payload.pnlPct))}\\)`,
    `Fees: ${escapeMarkdownV2(formatUsd(payload.fees))}`,
    `Max DD: ${escapeMarkdownV2(formatPercent(payload.maxDdPct))}`,
    `Open: ${payload.openPositions} positions`
  ].join("\n");
}

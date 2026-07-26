import { z } from "zod";

import { code, escapeMarkdownV2, formatHoldDuration, formatPercent, formatQty, formatUsd, pnlEmoji, signedUsd } from "../format/currency.js";

export const positionClosedSchema = z
  .object({
    symbol: z.string(),
    side: z.string().default("long"),
    qty: z.coerce.number().default(0),
    entry: z.coerce.number().optional(),
    avgEntry: z.coerce.number().optional(),
    exit: z.coerce.number().optional(),
    exitPrice: z.coerce.number().optional(),
    pnl: z.coerce.number(),
    pnlPct: z.coerce.number().optional(),
    hold: z.union([z.string(), z.number()]).optional(),
    holdMs: z.coerce.number().optional()
  })
  .passthrough();

export type PositionClosedPayload = z.infer<typeof positionClosedSchema>;

export function formatPositionClosed(payload: PositionClosedPayload): string {
  const entry = payload.entry ?? payload.avgEntry ?? 0;
  const exit = payload.exit ?? payload.exitPrice ?? 0;
  const pnlPct = payload.pnlPct ?? (entry === 0 ? 0 : ((exit - entry) / entry) * 100);
  const hold = payload.hold ?? payload.holdMs;

  return [
    `📊 *CLOSED* ${escapeMarkdownV2(payload.side.toUpperCase())} ${code(payload.symbol)} ${escapeMarkdownV2(formatQty(payload.qty))}`,
    `entry ${escapeMarkdownV2(formatUsd(entry))} → exit ${escapeMarkdownV2(formatUsd(exit))}`,
    `${pnlEmoji(payload.pnl)} PnL ${escapeMarkdownV2(signedUsd(payload.pnl))} \\(${escapeMarkdownV2(formatPercent(pnlPct))}\\)`,
    `hold ${escapeMarkdownV2(formatHoldDuration(hold))}`
  ].join("\n");
}

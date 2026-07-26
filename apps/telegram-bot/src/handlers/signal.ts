import { z } from "zod";

import { code, escapeMarkdownV2, formatNumber } from "../format/currency.js";

export const signalFinalSchema = z
  .object({
    symbol: z.string(),
    side: z.string(),
    score: z.coerce.number(),
    ta: z.coerce.number().optional(),
    ml: z.coerce.number().optional(),
    arb: z.coerce.number().optional(),
    sentiment: z.coerce.number().optional()
  })
  .passthrough();

export type SignalFinalPayload = z.infer<typeof signalFinalSchema>;

export function formatSignalFinal(payload: SignalFinalPayload): string {
  const parts = [
    `TA ${formatNumber(payload.ta ?? 0, 2)}`,
    `ML ${formatNumber(payload.ml ?? 0, 2)}`,
    `ARB ${formatNumber(payload.arb ?? 0, 2)}`,
    `SENT ${formatNumber(payload.sentiment ?? 0, 2)}`
  ].join(", ");

  return `🎯 *Signal* ${escapeMarkdownV2(payload.side.toUpperCase())} ${code(payload.symbol)} score ${escapeMarkdownV2(formatNumber(payload.score, 2))} \\(${escapeMarkdownV2(parts)}\\)`;
}

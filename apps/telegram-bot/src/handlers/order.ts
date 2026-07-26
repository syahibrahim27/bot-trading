import { z } from "zod";

import { code, escapeMarkdownV2, formatQty, formatUsd } from "../format/currency.js";

export const orderFilledSchema = z
  .object({
    symbol: z.string(),
    side: z.string(),
    qty: z.coerce.number(),
    price: z.coerce.number().optional(),
    avgFillPrice: z.coerce.number().optional(),
    orderId: z.string().optional(),
    clientOrderId: z.string().optional()
  })
  .passthrough();

export type OrderFilledPayload = z.infer<typeof orderFilledSchema>;

export function formatOrderFilled(payload: OrderFilledPayload): string {
  const price = payload.price ?? payload.avgFillPrice ?? 0;
  const orderId = payload.orderId ?? payload.clientOrderId ?? "n/a";

  return `✅ *FILLED* ${escapeMarkdownV2(payload.side.toUpperCase())} ${escapeMarkdownV2(formatQty(payload.qty))} ${code(payload.symbol)} @ ${escapeMarkdownV2(formatUsd(price))} \\(order ${code(orderId)}\\)`;
}

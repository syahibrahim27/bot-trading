import { z } from "zod";

import { code, escapeMarkdownV2 } from "../format/currency.js";

export const healthAlertSchema = z
  .object({
    service: z.string(),
    status: z.string().default("down"),
    lastHeartbeat: z.string().optional(),
    message: z.string().optional()
  })
  .passthrough();

export type HealthAlertPayload = z.infer<typeof healthAlertSchema>;

export function formatHealthAlert(payload: HealthAlertPayload): string {
  const status = payload.status === "down" ? "🔴" : "🟠";
  const heartbeat = payload.lastHeartbeat ? ` \\(last heartbeat ${escapeMarkdownV2(payload.lastHeartbeat)}\\)` : "";
  const message = payload.message ? `\n${escapeMarkdownV2(payload.message)}` : "";

  return `${status} Service ${code(payload.service)} ${escapeMarkdownV2(payload.status)}${heartbeat}\\.${message}`;
}

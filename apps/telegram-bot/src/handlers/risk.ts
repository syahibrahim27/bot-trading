import { z } from "zod";

import { escapeMarkdownV2 } from "../format/currency.js";

export const riskEventSchema = z
  .object({
    event: z.string().optional(),
    type: z.string().optional(),
    reason: z.string().default("risk limit"),
    detail: z.string().optional(),
    adminMention: z.string().optional()
  })
  .passthrough();

export type RiskEventPayload = z.infer<typeof riskEventSchema>;

export function formatRiskEvent(payload: RiskEventPayload): string {
  const event = (payload.event ?? payload.type ?? "risk_event").replaceAll("_", " ").toUpperCase();
  const mention = payload.adminMention ? `${escapeMarkdownV2(payload.adminMention)}\n` : "";
  const detail = payload.detail ? `\n${escapeMarkdownV2(payload.detail)}` : "";

  return `${mention}⚠️ *${escapeMarkdownV2(event)}* \nreason: ${escapeMarkdownV2(payload.reason)}${detail}`;
}

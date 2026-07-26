import type { Telegraf } from "telegraf";

import type { AppConfig } from "../config.js";
import { code, escapeMarkdownV2, formatUsd, pnlEmoji, signedUsd } from "../format/currency.js";
import { commandsReceivedTotal } from "../metrics.js";
import { prisma } from "../lib/db.js";
import { requireAdmin } from "../lib/authz.js";
import type { RedisClient } from "../lib/redis.js";

function toNumber(value: { toNumber(): number } | number | string | null | undefined): number {
  if (value === null || value === undefined) return 0;
  if (typeof value === "number") return value;
  if (typeof value === "string") return Number(value);
  return value.toNumber();
}

export function registerStatusCommand(bot: Telegraf, config: AppConfig, redis: RedisClient): void {
  bot.command("status", async (ctx) => {
    commandsReceivedTotal.inc({ cmd: "status" });
    if (!(await requireAdmin(ctx, config))) return;

    const [openPositions, latestPnl, killSwitch] = await Promise.all([
      prisma.position.count({ where: { status: "open" } }),
      prisma.pnlDaily.findFirst({ orderBy: { date: "desc" } }),
      redis.get("kill_switch:active")
    ]);

    const equity = toNumber(latestPnl?.maxEquity);
    const pnlToday = toNumber(latestPnl?.realizedPnl) + toNumber(latestPnl?.unrealizedPnl);
    const killActive = ["1", "true", "active"].includes(String(killSwitch).toLowerCase());

    await ctx.reply(
      [
        "🧭 *Status*",
        `Kill switch: ${killActive ? "⚠️ ACTIVE" : "✅ inactive"}`,
        `Equity: ${escapeMarkdownV2(formatUsd(equity))}`,
        `${pnlEmoji(pnlToday)} Today: ${escapeMarkdownV2(signedUsd(pnlToday))}`,
        `Open positions: ${openPositions}`,
        `Redis: ${code("connected")}`,
        `DB: ${code("connected")}`
      ].join("\n"),
      { parse_mode: "MarkdownV2" }
    );
  });
}

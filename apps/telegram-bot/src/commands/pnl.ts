import type { Telegraf } from "telegraf";

import type { AppConfig } from "../config.js";
import { formatPnlSummary, type PnlSummary } from "../format/tables.js";
import { commandsReceivedTotal } from "../metrics.js";
import { requireAdmin } from "../lib/authz.js";
import { prisma } from "../lib/db.js";
import type { PnlDaily } from "../generated/prisma/index.js";

const validPeriods = new Set(["today", "7d", "30d", "all"]);

function toNumber(value: { toNumber(): number } | number | string): number {
  if (typeof value === "number") return value;
  if (typeof value === "string") return Number(value);
  return value.toNumber();
}

export function registerPnlCommand(bot: Telegraf, config: AppConfig): void {
  bot.command("pnl", async (ctx) => {
    commandsReceivedTotal.inc({ cmd: "pnl" });
    if (!(await requireAdmin(ctx, config))) return;

    const [, requestedPeriod = "today"] = ctx.message.text.trim().split(/\s+/);
    const period = validPeriods.has(requestedPeriod) ? requestedPeriod : "today";
    const take = period === "today" ? 1 : period === "7d" ? 7 : period === "30d" ? 30 : undefined;

    const rows: PnlDaily[] =
      take === undefined
        ? await prisma.pnlDaily.findMany({ orderBy: { date: "desc" } })
        : await prisma.pnlDaily.findMany({
            take,
            orderBy: { date: "desc" }
          });

    const summary: PnlSummary = rows.reduce<PnlSummary>(
      (acc: PnlSummary, row: PnlDaily) => ({
        trades: acc.trades + row.tradesCount,
        wins: acc.wins + row.winCount,
        losses: acc.losses + row.lossCount,
        pnl: acc.pnl + toNumber(row.realizedPnl) + toNumber(row.unrealizedPnl),
        fees: acc.fees + toNumber(row.feesPaid),
        maxDrawdownPct: Math.min(acc.maxDrawdownPct, toNumber(row.drawdownPct))
      }),
      { trades: 0, wins: 0, losses: 0, pnl: 0, fees: 0, maxDrawdownPct: 0 }
    );

    await ctx.reply(formatPnlSummary(period, summary), { parse_mode: "MarkdownV2" });
  });
}

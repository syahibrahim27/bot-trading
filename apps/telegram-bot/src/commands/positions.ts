import type { Telegraf } from "telegraf";

import type { AppConfig } from "../config.js";
import { formatPositionRows } from "../format/tables.js";
import { commandsReceivedTotal } from "../metrics.js";
import { requireAdmin } from "../lib/authz.js";
import { prisma } from "../lib/db.js";
import type { Position } from "../generated/prisma/index.js";

function toNumber(value: { toNumber(): number } | number | string): number {
  if (typeof value === "number") return value;
  if (typeof value === "string") return Number(value);
  return value.toNumber();
}

export function registerPositionsCommand(bot: Telegraf, config: AppConfig): void {
  bot.command("positions", async (ctx) => {
    commandsReceivedTotal.inc({ cmd: "positions" });
    if (!(await requireAdmin(ctx, config))) return;

    const positions: Position[] = await prisma.position.findMany({
      where: { status: "open" },
      orderBy: { openedAt: "desc" },
      take: 20
    });

    await ctx.reply(
      formatPositionRows(
        positions.map((position: Position) => ({
          symbol: position.symbol,
          side: position.side,
          qty: toNumber(position.qty),
          avgEntry: toNumber(position.avgEntry),
          currentPrice: toNumber(position.currentPrice),
          unrealizedPnl: toNumber(position.unrealizedPnl)
        }))
      ),
      { parse_mode: "MarkdownV2" }
    );
  });
}

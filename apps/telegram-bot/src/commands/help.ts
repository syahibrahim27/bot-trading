import type { Telegraf } from "telegraf";

import type { AppConfig } from "../config.js";
import { escapeMarkdownV2 } from "../format/currency.js";
import { commandsReceivedTotal } from "../metrics.js";
import { requireAdmin } from "../lib/authz.js";

export function registerHelpCommand(bot: Telegraf, config: AppConfig): void {
  bot.command("help", async (ctx) => {
    commandsReceivedTotal.inc({ cmd: "help" });
    if (!(await requireAdmin(ctx, config))) return;

    await ctx.reply(
      [
        "🤖 *Trading bot commands*",
        escapeMarkdownV2("/status - service health, equity, open positions"),
        escapeMarkdownV2("/positions - open positions and unrealized PnL"),
        escapeMarkdownV2("/pnl [today|7d|30d|all] - PnL summary"),
        escapeMarkdownV2("/killswitch on confirm - activate kill switch"),
        escapeMarkdownV2("/killswitch off - deactivate kill switch")
      ].join("\n"),
      { parse_mode: "MarkdownV2" }
    );
  });
}

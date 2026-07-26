import type { Telegraf } from "telegraf";

import type { AppConfig } from "../config.js";
import { escapeMarkdownV2 } from "../format/currency.js";
import { commandsReceivedTotal } from "../metrics.js";
import { requireAdmin } from "../lib/authz.js";
import { prisma } from "../lib/db.js";
import type { RedisClient } from "../lib/redis.js";

function messageText(ctx: unknown): string {
  const maybeText = (ctx as { message?: { text?: unknown } }).message?.text;
  return typeof maybeText === "string" ? maybeText : "";
}

export function registerKillSwitchCommand(bot: Telegraf, config: AppConfig, redis: RedisClient): void {
  bot.command("killswitch", async (ctx) => {
    commandsReceivedTotal.inc({ cmd: "killswitch" });
    if (!(await requireAdmin(ctx, config))) return;

    const [, action, confirmation] = messageText(ctx).trim().split(/\s+/);

    if (action === "on" && confirmation === "confirm") {
      await redis.set("kill_switch:active", "1", "EX", 86_400);
      await redis.publish(
        "notify:risk_event",
        JSON.stringify({
          event: "kill_switch_activated",
          reason: "manual telegram command",
          detail: `chat_id=${ctx.chat.id}`
        })
      );
      await prisma.riskEvent.create({
        data: {
          ts: new Date(),
          eventType: "killSwitchManual",
          severity: 5,
          payload: { source: "telegram", chatId: String(ctx.chat.id) }
        }
      });
      await ctx.reply("⚠️ *Kill switch activated*\\. All executors should stop trading\\.", {
        parse_mode: "MarkdownV2"
      });
      return;
    }

    if (action === "off") {
      await redis.del("kill_switch:active");
      await ctx.reply("✅ *Kill switch deactivated*\\.", { parse_mode: "MarkdownV2" });
      return;
    }

    await ctx.reply(escapeMarkdownV2("Usage: /killswitch on confirm | /killswitch off"), {
      parse_mode: "MarkdownV2"
    });
  });
}

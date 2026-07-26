import crypto from "node:crypto";

import { Telegraf } from "telegraf";

import { registerHelpCommand } from "./commands/help.js";
import { registerKillSwitchCommand } from "./commands/killswitch.js";
import { registerPnlCommand } from "./commands/pnl.js";
import { registerPositionsCommand } from "./commands/positions.js";
import { registerStatusCommand } from "./commands/status.js";
import { config } from "./config.js";
import { handlersByChannel, notificationChannels, type NotificationChannel } from "./handlers/index.js";
import { startMetricsServer } from "./metrics.js";
import { createRedis } from "./lib/redis.js";
import { TelegramQueue } from "./lib/telegramQueue.js";
import { logger } from "./lib/logger.js";
import { prisma } from "./lib/db.js";

function parseJsonPayload(message: string): unknown {
  return JSON.parse(message) as unknown;
}

function notifHash(channel: string, message: string): string {
  return crypto.createHash("sha256").update(`${channel}:${message}`).digest("hex");
}

function isNotificationChannel(channel: string): channel is NotificationChannel {
  return channel in handlersByChannel;
}

async function main(): Promise<void> {
  const bot = new Telegraf(config.botToken);
  const redis = createRedis(config);
  const subscriber = createRedis(config);
  const metricsServer = startMetricsServer(config.prometheusPort);
  const queue = new TelegramQueue(bot, config.telegramRateLimitPerSecond, logger);

  registerHelpCommand(bot, config);
  registerStatusCommand(bot, config, redis);
  registerPositionsCommand(bot, config);
  registerPnlCommand(bot, config);
  registerKillSwitchCommand(bot, config, redis);

  subscriber.on("error", (error: Error) => logger.error({ error }, "redis subscriber error"));
  redis.on("error", (error: Error) => logger.error({ error }, "redis command client error"));

  subscriber.on("message", (channel: string, message: string) => {
    void (async () => {
    if (!isNotificationChannel(channel)) return;

    const handler = handlersByChannel[channel];
    if (handler.type === "signal_final" && !config.enableSignalNotifications) {
      return;
    }

    const hash = notifHash(channel, message);
    const dedupResult = await redis.set(`notif_hash:${hash}`, "1", "EX", config.notifDedupTtlSeconds, "NX");
    if (dedupResult !== "OK") {
      logger.debug({ channel }, "duplicate notification skipped");
      return;
    }

    try {
      const payload = parseJsonPayload(message);
      const formatted = handler.format(payload);
      for (const chatId of config.adminChatIds) {
        queue.enqueue(chatId, formatted, handler.type);
      }
      logger.info({ channel, type: handler.type, queueSize: queue.size() }, "notification queued");
    } catch (error) {
      logger.warn({ error, channel, message }, "invalid notification payload");
    }
    })();
  });

  await subscriber.subscribe(...notificationChannels);
  queue.start();
  await bot.launch();

  logger.info(
    {
      channels: notificationChannels,
      admins: config.adminChatIds.length,
      metricsPort: config.prometheusPort
    },
    "telegram bot started"
  );

  const shutdown = async (signal: NodeJS.Signals): Promise<void> => {
    logger.info({ signal }, "shutting down");
    queue.stop();
    bot.stop(signal);
    metricsServer.close();
    await subscriber.quit();
    await redis.quit();
    await prisma.$disconnect();
  };

  process.once("SIGINT", () => {
    void shutdown("SIGINT");
  });
  process.once("SIGTERM", () => {
    void shutdown("SIGTERM");
  });
}

main().catch((error: unknown) => {
  logger.fatal({ error }, "telegram bot crashed");
  process.exitCode = 1;
});

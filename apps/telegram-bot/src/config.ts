import "dotenv/config";

import { z } from "zod";

const booleanFromEnv = z
  .string()
  .optional()
  .transform((value) => ["1", "true", "yes", "on"].includes((value ?? "").toLowerCase()));

const intFromEnv = (defaultValue: number) =>
  z
    .string()
    .optional()
    .transform((value) => {
      if (!value) return defaultValue;
      const parsed = Number.parseInt(value, 10);
      if (!Number.isFinite(parsed) || parsed <= 0) return defaultValue;
      return parsed;
    });

const envSchema = z.object({
  BOT_TOKEN: z.string().min(1, "BOT_TOKEN is required"),
  REDIS_URL: z.string().url().default("redis://localhost:6379"),
  DATABASE_URL: z.string().min(1, "DATABASE_URL is required"),
  ADMIN_CHAT_IDS: z.string().min(1, "ADMIN_CHAT_IDS is required"),
  ENABLE_SIGNAL_NOTIFICATIONS: booleanFromEnv.default("false"),
  TELEGRAM_RATE_LIMIT_PER_SECOND: intFromEnv(30),
  NOTIF_DEDUP_TTL_SECONDS: intFromEnv(300),
  PROMETHEUS_PORT: intFromEnv(9104),
  LOG_LEVEL: z.string().default("info")
});

const env = envSchema.parse(process.env);

const adminChatIds = env.ADMIN_CHAT_IDS.split(",")
  .map((id) => id.trim())
  .filter(Boolean);

if (adminChatIds.length === 0) {
  throw new Error("ADMIN_CHAT_IDS must include at least one Telegram chat id");
}

export const config = {
  botToken: env.BOT_TOKEN,
  redisUrl: env.REDIS_URL,
  databaseUrl: env.DATABASE_URL,
  adminChatIds,
  enableSignalNotifications: env.ENABLE_SIGNAL_NOTIFICATIONS,
  telegramRateLimitPerSecond: env.TELEGRAM_RATE_LIMIT_PER_SECOND,
  notifDedupTtlSeconds: env.NOTIF_DEDUP_TTL_SECONDS,
  prometheusPort: env.PROMETHEUS_PORT,
  logLevel: env.LOG_LEVEL
} as const;

export type AppConfig = typeof config;

import { Redis } from "ioredis";

import type { AppConfig } from "../config.js";

export type RedisClient = Redis;

export function createRedis(config: AppConfig): RedisClient {
  return new Redis(config.redisUrl, {
    maxRetriesPerRequest: null,
    retryStrategy(times: number) {
      return Math.min(1000 * 2 ** Math.min(times, 5), 30_000);
    }
  });
}

export async function setWithTtl(redis: RedisClient, key: string, value: string, ttlSeconds: number): Promise<void> {
  await redis.set(key, value, "EX", ttlSeconds);
}

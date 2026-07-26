import Redis from "ioredis";

const globalForRedis = globalThis as unknown as { redis?: Redis };

export function redis() {
  if (!globalForRedis.redis) {
    globalForRedis.redis = new Redis(process.env.REDIS_URL ?? "redis://localhost:6379/0", {
      maxRetriesPerRequest: null
    });
  }
  return globalForRedis.redis;
}

export function duplicateRedis() {
  return redis().duplicate();
}

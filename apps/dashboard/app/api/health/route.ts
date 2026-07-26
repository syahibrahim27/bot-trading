import { NextResponse } from "next/server";

import { prisma } from "@/lib/db";
import { redis } from "@/lib/redis";

export const dynamic = "force-dynamic";

export async function GET() {
  const startedAt = Date.now();
  const [dbResult, redisResult, streamResult] = await Promise.allSettled([
    prisma.$queryRaw`SELECT 1`,
    redis().ping(),
    Promise.all([redis().xlen("signal:ta"), redis().xlen("signal:final")])
  ]);

  const dbOk = dbResult.status === "fulfilled";
  const redisOk = redisResult.status === "fulfilled" && redisResult.value === "PONG";
  const streamLengths = streamResult.status === "fulfilled" ? streamResult.value : [0, 0];
  const healthy = dbOk && redisOk;

  return NextResponse.json(
    {
      status: healthy ? "ok" : "degraded",
      db: dbOk ? "ok" : "error",
      redis: redisOk ? "ok" : "error",
      streams: {
        signalTa: streamLengths[0],
        signalFinal: streamLengths[1]
      },
      latencyMs: Date.now() - startedAt
    },
    { status: healthy ? 200 : 503 }
  );
}

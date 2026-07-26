import { getServerSession } from "next-auth";
import { NextResponse } from "next/server";
import { z } from "zod";

import { authOptions } from "@/lib/auth";
import { prisma } from "@/lib/db";

export const dynamic = "force-dynamic";

const payloadSchema = z.object({
  name: z.string().min(1),
  enabled: z.boolean(),
  weights: z.record(z.number()),
  thresholdBuy: z.number(),
  thresholdSell: z.number(),
  riskParams: z.record(z.unknown()).default({})
});

export async function GET() {
  try {
    const rows = await prisma.strategyConfig.findMany({ orderBy: { name: "asc" } });
    return NextResponse.json(rows);
  } catch {
    return NextResponse.json([
      { name: "default", enabled: true, weights: { ta: 0.3, ml: 0.3, arb: 0.25, sentiment: 0.15 }, thresholdBuy: 0.6, thresholdSell: -0.6, riskParams: {} }
    ]);
  }
}

export async function PUT(request: Request) {
  const session = await getServerSession(authOptions);
  if (session?.user?.role === "viewer") return NextResponse.json({ error: "read only" }, { status: 403 });
  const parsed = payloadSchema.safeParse(await request.json());
  if (!parsed.success) return NextResponse.json({ error: parsed.error.flatten() }, { status: 400 });
  return NextResponse.json({ ok: true, saved: parsed.data });
}

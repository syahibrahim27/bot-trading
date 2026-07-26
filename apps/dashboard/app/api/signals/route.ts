import { NextResponse } from "next/server";

import { prisma } from "@/lib/db";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const rows = await prisma.signal.findMany({ orderBy: { ts: "desc" }, take: 100 });
    return NextResponse.json(
      rows.map((row: any) => ({
        id: row.id,
        ts: row.ts.toISOString(),
        strategy: row.strategy,
        symbol: row.symbol,
        side: row.side,
        confidence: Number(row.confidence),
        score: Number(row.score),
        reason: typeof row.rawOutput === "object" && row.rawOutput ? String((row.rawOutput as { reason?: string }).reason ?? "") : ""
      }))
    );
  } catch {
    return NextResponse.json([]);
  }
}

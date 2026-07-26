import { NextResponse } from "next/server";

import { prisma } from "@/lib/db";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const rows = await prisma.position.findMany({ orderBy: { openedAt: "desc" }, take: 100 });
    return NextResponse.json(
      rows.map((row: any) => ({
        id: row.id,
        symbol: row.symbol,
        side: row.side,
        qty: Number(row.qty),
        avgEntry: Number(row.avgEntry),
        currentPrice: Number(row.currentPrice),
        unrealizedPnl: Number(row.unrealizedPnl),
        stopLoss: row.stopLoss ? Number(row.stopLoss) : null,
        takeProfit: row.takeProfit ? Number(row.takeProfit) : null,
        openedAt: row.openedAt.toISOString(),
        mode: row.mode,
        status: row.status
      }))
    );
  } catch {
    return NextResponse.json([]);
  }
}

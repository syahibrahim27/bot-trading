import { NextResponse } from "next/server";

import { prisma } from "@/lib/db";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const rows = await prisma.order.findMany({ orderBy: { createdAt: "desc" }, take: 100 });
    return NextResponse.json(
      rows.map((row: any) => ({
        id: row.id,
        clientOrderId: row.clientOrderId,
        exchange: row.exchange,
        symbol: row.symbol,
        side: row.side,
        type: row.type,
        qty: Number(row.qty),
        price: row.price ? Number(row.price) : null,
        status: row.status,
        mode: row.mode,
        createdAt: row.createdAt.toISOString()
      }))
    );
  } catch {
    return NextResponse.json([]);
  }
}

import { prisma } from "@/lib/db";
import { sseHeartbeat, sseMessage } from "@/lib/sse";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    async start(controller) {
      const heartbeat = setInterval(() => controller.enqueue(encoder.encode(sseHeartbeat())), 15000);
      const seen = new Set<string>();
      const poll = setInterval(async () => {
        try {
          const rows = await prisma.position.findMany({ orderBy: { openedAt: "desc" }, take: 20 });
          for (const row of rows.reverse()) {
            const version = `${row.id}:${row.currentPrice.toString()}:${row.unrealizedPnl.toString()}:${row.status}`;
            if (seen.has(version)) continue;
            seen.add(version);
            controller.enqueue(
              encoder.encode(
                sseMessage("message", {
                  id: row.id,
                  exchange: row.exchange,
                  symbol: row.symbol,
                  side: row.side,
                  qty: Number(row.qty),
                  avgEntry: Number(row.avgEntry),
                  currentPrice: Number(row.currentPrice),
                  unrealizedPnl: Number(row.unrealizedPnl),
                  realizedPnl: Number(row.realizedPnl),
                  status: row.status,
                  mode: row.mode,
                  openedAt: row.openedAt.toISOString(),
                  closedAt: row.closedAt?.toISOString() ?? null
                })
              )
            );
          }
        } catch (error) {
          controller.enqueue(encoder.encode(sseMessage("error", { message: String(error) })));
        }
      }, 2000);
      request.signal.addEventListener("abort", () => {
        clearInterval(heartbeat);
        clearInterval(poll);
        controller.close();
      });
    }
  });
  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive"
    }
  });
}

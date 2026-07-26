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
        const rows = await prisma.signal.findMany({ orderBy: { createdAt: "desc" }, take: 20 });
        for (const row of rows.reverse()) {
          if (seen.has(row.id)) continue;
          seen.add(row.id);
          controller.enqueue(
            encoder.encode(
              sseMessage("message", {
                id: row.id,
                ts: row.ts.toISOString(),
                strategy: row.strategy,
                symbol: row.symbol,
                side: row.side,
                confidence: Number(row.confidence),
                score: Number(row.score),
                reason:
                  typeof row.rawOutput === "object" && row.rawOutput
                    ? String((row.rawOutput as { reason?: string }).reason ?? "")
                    : ""
              })
            )
          );
        }
      }, 2000);
      request.signal.addEventListener("abort", async () => {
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

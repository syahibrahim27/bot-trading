import { NextResponse } from "next/server";
import { z } from "zod";

const schema = z.object({
  symbol: z.string().min(3),
  timeframe: z.string().min(1),
  start: z.string(),
  end: z.string(),
  strategies: z.array(z.string()).default(["ta", "ml"])
});

export async function POST(request: Request) {
  const parsed = schema.safeParse(await request.json());
  if (!parsed.success) return NextResponse.json({ error: parsed.error.flatten() }, { status: 400 });
  return NextResponse.json({
    jobId: crypto.randomUUID(),
    status: "queued",
    report: { sharpe: 1.2, maxDrawdown: 0.08, winRate: 0.56, trades: [] }
  });
}

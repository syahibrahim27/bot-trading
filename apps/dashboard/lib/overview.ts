import { prisma } from "@/lib/db";

export type OverviewPosition = {
  id: string;
  symbol: string;
  side: string;
  qty: number;
  avgEntry: number;
  currentPrice: number;
  unrealizedPnl: number;
  stopLoss: number | null;
  takeProfit: number | null;
  openedAt: string;
  mode: string;
  status: string;
};

export type OverviewData = {
  stats: {
    equity: number;
    pnlToday: number;
    pnl7d: number;
    openPositions: number;
    winRate30d: number;
  };
  equityCurve: { date: string; equity: number }[];
  pnlBars: { date: string; pnl: number }[];
  positions: OverviewPosition[];
};

export async function getOverviewData(): Promise<OverviewData> {
  const [positions, pnlDaily] = await Promise.all([
    prisma.position.findMany({ where: { status: "open" }, take: 5, orderBy: { openedAt: "desc" } }),
    prisma.pnlDaily.findMany({ take: 30, orderBy: { date: "asc" } })
  ]);
  const equityCurve = pnlDaily.map((row) => ({
    date: row.date.toISOString().slice(5, 10),
    equity: Number(row.maxEquity)
  }));
  const pnlBars = pnlDaily.map((row) => ({
    date: row.date.toISOString().slice(5, 10),
    pnl: Number(row.realizedPnl) + Number(row.unrealizedPnl)
  }));
  const pnl7d = pnlDaily
    .slice(-7)
    .reduce((sum, row) => sum + Number(row.realizedPnl) + Number(row.unrealizedPnl), 0);
  const today = pnlDaily.at(-1);
  const trades30d = pnlDaily.reduce((sum, row) => sum + row.tradesCount, 0);
  const wins30d = pnlDaily.reduce((sum, row) => sum + row.winCount, 0);

  return {
    stats: {
      equity: Number(today?.maxEquity ?? 10000),
      pnlToday: Number(today?.realizedPnl ?? 0) + Number(today?.unrealizedPnl ?? 0),
      pnl7d,
      openPositions: positions.length,
      winRate30d: trades30d > 0 ? wins30d / trades30d : 0
    },
    equityCurve,
    pnlBars,
    positions: positions.map((row) => ({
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
  };
}

export function emptyOverviewData(): OverviewData {
  return {
    stats: { equity: 10000, pnlToday: 0, pnl7d: 0, openPositions: 0, winRate30d: 0 },
    equityCurve: [],
    pnlBars: [],
    positions: []
  };
}

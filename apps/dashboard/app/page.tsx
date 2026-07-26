import { EquityCurve } from "@/components/charts/EquityCurve";
import { PnlBar } from "@/components/charts/PnlBar";
import { HealthIndicators } from "@/components/status/HealthIndicators";
import { PositionsTable } from "@/components/tables/PositionsTable";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { usd } from "@/lib/format";
import { emptyOverviewData, getOverviewData } from "@/lib/overview";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  const data = await getOverviewData().catch(() => emptyOverviewData());
  const cards = [
    ["Equity", usd.format(data.stats.equity)],
    ["PnL Today", usd.format(data.stats.pnlToday)],
    ["PnL 7d", usd.format(data.stats.pnl7d)],
    ["Open Positions", String(data.stats.openPositions)],
    ["Win Rate 30d", `${Math.round(data.stats.winRate30d * 100)}%`]
  ];
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold tracking-normal">Overview</h1>
        <HealthIndicators />
      </div>
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {cards.map(([label, value]) => (
          <Card key={label}>
            <CardHeader>
              <CardDescription>{label}</CardDescription>
              <CardTitle>{value}</CardTitle>
            </CardHeader>
          </Card>
        ))}
      </section>
      <section className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Equity Curve</CardTitle>
            <CardDescription>30 day account equity</CardDescription>
          </CardHeader>
          <CardContent><EquityCurve data={data.equityCurve} /></CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>PnL</CardTitle>
            <CardDescription>Daily realized and unrealized PnL</CardDescription>
          </CardHeader>
          <CardContent><PnlBar data={data.pnlBars} /></CardContent>
        </Card>
      </section>
      <Card>
        <CardHeader>
          <CardTitle>Open Positions</CardTitle>
          <CardDescription>Top live/paper positions with realtime stream support</CardDescription>
        </CardHeader>
        <CardContent><PositionsTable rows={data.positions} /></CardContent>
      </Card>
    </div>
  );
}

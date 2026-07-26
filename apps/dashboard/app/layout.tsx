import type { Metadata } from "next";
import { getServerSession } from "next-auth";

import "@/app/globals.css";
import { KillSwitchButton } from "@/components/kill-switch/KillSwitchButton";
import { Sidebar } from "@/components/nav/Sidebar";
import { AppProviders } from "@/components/providers/AppProviders";
import { Badge } from "@/components/ui/badge";
import { authOptions } from "@/lib/auth";
import { prisma } from "@/lib/db";
import { redis } from "@/lib/redis";

export const metadata: Metadata = {
  title: "Trading Bot Dashboard",
  description: "Monitoring and control plane for crypto trading bot"
};

async function topbarData() {
  try {
    const [pnl, kill] = await Promise.all([
      prisma.pnlDaily.findFirst({ orderBy: { date: "desc" } }),
      redis().get("kill_switch:active")
    ]);
    return {
      equity: Number(pnl?.maxEquity ?? 10000),
      pnlToday: Number(pnl?.realizedPnl ?? 0) + Number(pnl?.unrealizedPnl ?? 0),
      killActive: ["1", "true", "active"].includes(String(kill).toLowerCase())
    };
  } catch {
    return { equity: 10000, pnlToday: 0, killActive: false };
  }
}

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const session = await getServerSession(authOptions);
  const data = await topbarData();
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body>
        <AppProviders>
          <div className="flex min-h-screen">
            {session ? <Sidebar /> : null}
            <div className="flex min-w-0 flex-1 flex-col">
              {session ? (
                <header className="sticky top-0 flex h-16 items-center justify-between border-b bg-background/95 px-4 backdrop-blur">
                  <div className="flex items-center gap-3">
                    <Badge variant={data.killActive ? "destructive" : "secondary"}>
                      {data.killActive ? "Kill switch active" : "Trading enabled"}
                    </Badge>
                    <span className="text-sm text-muted-foreground">Equity ${data.equity.toFixed(2)}</span>
                    <span className="text-sm text-muted-foreground">PnL ${data.pnlToday.toFixed(2)}</span>
                  </div>
                  <KillSwitchButton compact />
                </header>
              ) : null}
              <main className="flex-1 p-4 md:p-6">{children}</main>
            </div>
          </div>
        </AppProviders>
      </body>
    </html>
  );
}

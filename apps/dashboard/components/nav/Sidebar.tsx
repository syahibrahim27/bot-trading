import Link from "next/link";
import {
  Activity,
  BarChart3,
  CandlestickChart,
  KeyRound,
  LayoutDashboard,
  ListChecks,
  Power,
  Settings,
  Shield,
  SlidersHorizontal,
  WalletCards
} from "lucide-react";

import { cn } from "@/lib/utils";

const nav = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/positions", label: "Positions", icon: WalletCards },
  { href: "/orders", label: "Orders", icon: ListChecks },
  { href: "/signals", label: "Signals", icon: Activity },
  { href: "/strategies", label: "Strategies", icon: SlidersHorizontal },
  { href: "/backtest", label: "Backtest", icon: BarChart3 },
  { href: "/settings", label: "Settings", icon: Settings },
  { href: "/settings/api-keys", label: "API Keys", icon: KeyRound },
  { href: "/settings/risk", label: "Risk", icon: Shield },
  { href: "/kill-switch", label: "Kill Switch", icon: Power }
];

export function Sidebar() {
  return (
    <aside className="hidden min-h-screen w-64 shrink-0 border-r bg-card md:block">
      <div className="flex h-16 items-center gap-3 border-b px-5">
        <CandlestickChart className="text-primary" />
        <div>
          <div className="font-semibold">Trading Bot</div>
          <div className="text-xs text-muted-foreground">Control Plane</div>
        </div>
      </div>
      <nav className="flex flex-col gap-1 p-3">
        {nav.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className={cn(
              "flex items-center gap-3 rounded-md px-3 py-2 text-sm text-muted-foreground hover:bg-secondary hover:text-foreground"
            )}
          >
            <item.icon />
            {item.label}
          </Link>
        ))}
      </nav>
    </aside>
  );
}

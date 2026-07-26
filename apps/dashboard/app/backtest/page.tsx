"use client";

import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function BacktestPage() {
  const [report, setReport] = useState<unknown>(null);
  async function submit(formData: FormData) {
    const response = await fetch("/api/backtest", {
      method: "POST",
      body: JSON.stringify({
        symbol: formData.get("symbol"),
        timeframe: formData.get("timeframe"),
        start: formData.get("start"),
        end: formData.get("end"),
        strategies: ["ta", "ml", "arb", "sentiment"]
      })
    });
    const payload = await response.json();
    setReport(payload);
    toast.success("Backtest queued");
  }
  return (
    <div className="grid gap-4 lg:grid-cols-[420px_1fr]">
      <Card>
        <CardHeader>
          <CardTitle>Backtest</CardTitle>
          <CardDescription>Replay historical data through aggregator, risk, and paper execution.</CardDescription>
        </CardHeader>
        <CardContent>
          <form action={submit} className="flex flex-col gap-4">
            <Label>Symbol<Input name="symbol" defaultValue="BTCUSDT" /></Label>
            <Label>Timeframe<Input name="timeframe" defaultValue="5m" /></Label>
            <Label>Start<Input name="start" type="date" /></Label>
            <Label>End<Input name="end" type="date" /></Label>
            <Button>Run Backtest</Button>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Report</CardTitle>
          <CardDescription>Sharpe, max drawdown, win rate, trade list, and equity curve.</CardDescription>
        </CardHeader>
        <CardContent>
          <pre className="overflow-auto rounded-md bg-muted p-4 text-sm">{JSON.stringify(report, null, 2)}</pre>
        </CardContent>
      </Card>
    </div>
  );
}

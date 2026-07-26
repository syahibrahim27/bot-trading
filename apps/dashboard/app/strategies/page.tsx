"use client";

import { useQuery } from "@tanstack/react-query";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type StrategyConfig = {
  name: string;
  enabled: boolean;
  weights: Record<string, number>;
  thresholdBuy: number;
  thresholdSell: number;
  riskParams: Record<string, unknown>;
};

export default function StrategiesPage() {
  const { data = [] } = useQuery<StrategyConfig[]>({
    queryKey: ["strategy-config"],
    queryFn: async () => (await fetch("/api/strategy-config")).json()
  });
  const config = data[0] ?? {
    name: "default",
    enabled: true,
    weights: { ta: 0.3, ml: 0.3, arb: 0.25, sentiment: 0.15 },
    thresholdBuy: 0.6,
    thresholdSell: -0.6,
    riskParams: {}
  };
  async function save(formData: FormData) {
    const payload: StrategyConfig = {
      name: String(formData.get("name")),
      enabled: formData.get("enabled") === "on",
      thresholdBuy: Number(formData.get("thresholdBuy")),
      thresholdSell: Number(formData.get("thresholdSell")),
      weights: {
        ta: Number(formData.get("ta")),
        ml: Number(formData.get("ml")),
        arb: Number(formData.get("arb")),
        sentiment: Number(formData.get("sentiment"))
      },
      riskParams: config.riskParams
    };
    const response = await fetch("/api/strategy-config", {
      method: "PUT",
      body: JSON.stringify(payload)
    });
    if (response.ok) toast.success("Strategy config saved");
    else toast.error("Save failed");
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>Strategies</CardTitle>
        <CardDescription>Weights and thresholds refresh in engines on their polling interval.</CardDescription>
      </CardHeader>
      <CardContent>
        <form action={save} className="grid max-w-3xl gap-4 md:grid-cols-2">
          <div className="flex flex-col gap-2">
            <Label htmlFor="name">Name</Label>
            <Input id="name" name="name" defaultValue={config.name} />
          </div>
          <div className="flex items-end gap-2">
            <input id="enabled" name="enabled" type="checkbox" defaultChecked={config.enabled} />
            <Label htmlFor="enabled">Enabled</Label>
          </div>
          {["ta", "ml", "arb", "sentiment"].map((key) => (
            <div className="flex flex-col gap-2" key={key}>
              <Label htmlFor={key}>{key.toUpperCase()} weight</Label>
              <Input id={key} name={key} type="number" step="0.01" defaultValue={config.weights[key] ?? 0} />
            </div>
          ))}
          <div className="flex flex-col gap-2">
            <Label htmlFor="thresholdBuy">Buy threshold</Label>
            <Input id="thresholdBuy" name="thresholdBuy" type="number" step="0.01" defaultValue={config.thresholdBuy} />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="thresholdSell">Sell threshold</Label>
            <Input id="thresholdSell" name="thresholdSell" type="number" step="0.01" defaultValue={config.thresholdSell} />
          </div>
          <Button className="md:col-span-2">Save</Button>
        </form>
      </CardContent>
    </Card>
  );
}

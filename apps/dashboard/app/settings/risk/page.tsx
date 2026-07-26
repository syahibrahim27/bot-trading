import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function RiskSettingsPage() {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Risk Settings</CardTitle>
        <CardDescription>Risk params consumed by aggregator and execution services.</CardDescription>
      </CardHeader>
      <CardContent>
        <form className="grid max-w-3xl gap-4 md:grid-cols-2">
          <Label>Max daily loss<Input defaultValue="0.03" /></Label>
          <Label>Max drawdown<Input defaultValue="0.10" /></Label>
          <Label>Risk per trade<Input defaultValue="0.01" /></Label>
          <Label>Max exposure per symbol<Input defaultValue="0.20" /></Label>
          <Label>Max concurrent positions<Input defaultValue="5" /></Label>
          <Label>Slippage budget<Input defaultValue="0.005" /></Label>
          <Button className="md:col-span-2">Save Risk Params</Button>
        </form>
      </CardContent>
    </Card>
  );
}

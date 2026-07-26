"use client";

import { useQuery } from "@tanstack/react-query";
import { toast } from "sonner";

import { KillSwitchButton } from "@/components/kill-switch/KillSwitchButton";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function KillSwitchPage() {
  const { data, refetch } = useQuery<{ active: boolean }>({
    queryKey: ["kill-switch"],
    queryFn: async () => (await fetch("/api/kill-switch")).json(),
    refetchInterval: 3000
  });
  async function deactivate() {
    const response = await fetch("/api/kill-switch", { method: "DELETE" });
    if (response.ok) {
      toast.success("Kill switch deactivated");
      refetch();
    } else {
      toast.error("Deactivate failed");
    }
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>Kill Switch</CardTitle>
        <CardDescription>Global halt for new execution and downstream order cancellation.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 p-5">
          Status: <strong>{data?.active ? "ACTIVE" : "inactive"}</strong>
        </div>
        <div className="flex flex-wrap gap-3">
          <KillSwitchButton />
          <Button variant="outline" onClick={deactivate}>Deactivate</Button>
        </div>
      </CardContent>
    </Card>
  );
}

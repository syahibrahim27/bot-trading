"use client";

import { useQuery } from "@tanstack/react-query";

import { PositionsTable, type PositionRow } from "@/components/tables/PositionsTable";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function PositionsPage() {
  const { data = [] } = useQuery<PositionRow[]>({
    queryKey: ["positions"],
    queryFn: async () => (await fetch("/api/positions")).json(),
    refetchInterval: 5000
  });
  return (
    <Card>
      <CardHeader>
        <CardTitle>Positions</CardTitle>
        <CardDescription>Open and closed exposure across paper and live modes.</CardDescription>
      </CardHeader>
      <CardContent><PositionsTable rows={data} /></CardContent>
    </Card>
  );
}

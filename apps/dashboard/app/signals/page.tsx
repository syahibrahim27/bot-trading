"use client";

import { useQuery } from "@tanstack/react-query";

import { SignalsTable, type SignalRow } from "@/components/tables/SignalsTable";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useSse } from "@/lib/use-sse";

export default function SignalsPage() {
  const { data = [] } = useQuery<SignalRow[]>({
    queryKey: ["signals"],
    queryFn: async () => (await fetch("/api/signals")).json()
  });
  const realtime = useSse<SignalRow>("/api/stream/signals", data);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Signals</CardTitle>
        <CardDescription>Realtime strategy and final signal feed.</CardDescription>
      </CardHeader>
      <CardContent><SignalsTable rows={realtime.length ? realtime : data} /></CardContent>
    </Card>
  );
}

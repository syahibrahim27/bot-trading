"use client";

import { useQuery } from "@tanstack/react-query";

import { OrdersTable, type OrderRow } from "@/components/tables/OrdersTable";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function OrdersPage() {
  const { data = [] } = useQuery<OrderRow[]>({
    queryKey: ["orders"],
    queryFn: async () => (await fetch("/api/orders")).json(),
    refetchInterval: 5000
  });
  return (
    <Card>
      <CardHeader>
        <CardTitle>Orders</CardTitle>
        <CardDescription>Order lifecycle, cancel controls, and execution mode.</CardDescription>
      </CardHeader>
      <CardContent><OrdersTable rows={data} /></CardContent>
    </Card>
  );
}

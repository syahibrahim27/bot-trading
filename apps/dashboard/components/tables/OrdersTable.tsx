"use client";

import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow
} from "@/components/ui/table";
import { compact, dateTime, usd } from "@/lib/format";

export type OrderRow = {
  id: string;
  clientOrderId: string;
  exchange: string;
  symbol: string;
  side: string;
  type: string;
  qty: number;
  price?: number | null;
  status: string;
  mode: string;
  createdAt: string;
};

export function OrdersTable({ rows, readOnly = false }: { rows: OrderRow[]; readOnly?: boolean }) {
  async function cancelOrder(id: string) {
    toast.info(`Cancel requested for ${id}`);
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Symbol</TableHead>
          <TableHead>Side</TableHead>
          <TableHead>Type</TableHead>
          <TableHead>Qty</TableHead>
          <TableHead>Price</TableHead>
          <TableHead>Status</TableHead>
          <TableHead>Mode</TableHead>
          <TableHead>Created</TableHead>
          <TableHead />
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => (
          <TableRow key={row.id}>
            <TableCell className="font-medium">{row.symbol}</TableCell>
            <TableCell>{row.side}</TableCell>
            <TableCell>{row.type}</TableCell>
            <TableCell>{compact.format(row.qty)}</TableCell>
            <TableCell>{row.price ? usd.format(row.price) : "-"}</TableCell>
            <TableCell>
              <Badge variant="outline">{row.status}</Badge>
            </TableCell>
            <TableCell>{row.mode}</TableCell>
            <TableCell>{dateTime(row.createdAt)}</TableCell>
            <TableCell>
              <Button
                variant="outline"
                size="sm"
                disabled={readOnly || !["pending", "submitted", "partial"].includes(row.status)}
                onClick={() => cancelOrder(row.id)}
              >
                Cancel
              </Button>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

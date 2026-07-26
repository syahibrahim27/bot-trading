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

export type PositionRow = {
  id: string;
  symbol: string;
  side: string;
  qty: number;
  avgEntry: number;
  currentPrice: number;
  unrealizedPnl: number;
  stopLoss?: number | null;
  takeProfit?: number | null;
  openedAt: string;
  mode: string;
  status: string;
};

export function PositionsTable({
  rows,
  readOnly = false
}: {
  rows: PositionRow[];
  readOnly?: boolean;
}) {
  async function closePosition(id: string) {
    const response = await fetch(`/api/positions/${id}/close`, { method: "POST" });
    if (response.ok) toast.success("Close request queued");
    else toast.error("Close request failed");
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Symbol</TableHead>
          <TableHead>Side</TableHead>
          <TableHead>Qty</TableHead>
          <TableHead>Entry</TableHead>
          <TableHead>Current</TableHead>
          <TableHead>PnL</TableHead>
          <TableHead>SL / TP</TableHead>
          <TableHead>Opened</TableHead>
          <TableHead>Mode</TableHead>
          <TableHead />
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => (
          <TableRow key={row.id}>
            <TableCell className="font-medium">{row.symbol}</TableCell>
            <TableCell>
              <Badge>{row.side}</Badge>
            </TableCell>
            <TableCell>{compact.format(row.qty)}</TableCell>
            <TableCell>{usd.format(row.avgEntry)}</TableCell>
            <TableCell>{usd.format(row.currentPrice)}</TableCell>
            <TableCell>{usd.format(row.unrealizedPnl)}</TableCell>
            <TableCell>
              {row.stopLoss ? usd.format(row.stopLoss) : "-"} /{" "}
              {row.takeProfit ? usd.format(row.takeProfit) : "-"}
            </TableCell>
            <TableCell>{dateTime(row.openedAt)}</TableCell>
            <TableCell>{row.mode}</TableCell>
            <TableCell>
              <Button
                variant="outline"
                size="sm"
                disabled={readOnly || row.status !== "open"}
                onClick={() => closePosition(row.id)}
              >
                Close
              </Button>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

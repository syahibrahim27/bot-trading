import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow
} from "@/components/ui/table";
import { dateTime } from "@/lib/format";

export type SignalRow = {
  id: string;
  ts: string;
  strategy: string;
  symbol: string;
  side: string;
  confidence: number;
  score: number;
  reason?: string;
};

export function SignalsTable({ rows }: { rows: SignalRow[] }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Time</TableHead>
          <TableHead>Strategy</TableHead>
          <TableHead>Symbol</TableHead>
          <TableHead>Side</TableHead>
          <TableHead>Score</TableHead>
          <TableHead>Confidence</TableHead>
          <TableHead>Reason</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => (
          <TableRow key={row.id}>
            <TableCell>{dateTime(row.ts)}</TableCell>
            <TableCell>
              <Badge variant="secondary">{row.strategy}</Badge>
            </TableCell>
            <TableCell className="font-medium">{row.symbol}</TableCell>
            <TableCell>{row.side}</TableCell>
            <TableCell>{row.score.toFixed(3)}</TableCell>
            <TableCell>{row.confidence.toFixed(3)}</TableCell>
            <TableCell className="max-w-96 truncate">{row.reason ?? "-"}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

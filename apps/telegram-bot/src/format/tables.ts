import { code, escapeMarkdownV2, formatPercent, formatQty, formatUsd, pnlEmoji, signedUsd } from "./currency.js";

export type PositionRow = {
  symbol: string;
  side: string;
  qty: number;
  avgEntry: number;
  currentPrice: number;
  unrealizedPnl: number;
};

export function formatPositionRows(rows: PositionRow[]): string {
  if (rows.length === 0) return escapeMarkdownV2("No open positions.");

  return rows
    .map((row) => {
      const entry = formatUsd(row.avgEntry);
      const mark = formatUsd(row.currentPrice);
      const pnlPct = row.avgEntry === 0 ? 0 : ((row.currentPrice - row.avgEntry) / row.avgEntry) * 100;
      const side = row.side.toUpperCase();
      return [
        `${pnlEmoji(row.unrealizedPnl)} ${code(row.symbol)} ${escapeMarkdownV2(side)} ${escapeMarkdownV2(formatQty(row.qty))}`,
        `entry ${escapeMarkdownV2(entry)} → mark ${escapeMarkdownV2(mark)}`,
        `uPnL ${escapeMarkdownV2(signedUsd(row.unrealizedPnl))} \\(${escapeMarkdownV2(formatPercent(pnlPct))}\\)`
      ].join("\n");
    })
    .join("\n\n");
}

export type PnlSummary = {
  trades: number;
  wins: number;
  losses: number;
  pnl: number;
  fees: number;
  maxDrawdownPct: number;
};

export function formatPnlSummary(period: string, summary: PnlSummary): string {
  const winRate = summary.trades === 0 ? 0 : (summary.wins / summary.trades) * 100;
  return [
    `📈 *${escapeMarkdownV2(`PnL ${period}`)}*`,
    `${pnlEmoji(summary.pnl)} PnL: ${escapeMarkdownV2(signedUsd(summary.pnl))}`,
    `Trades: ${summary.trades} \\(${summary.wins}W/${summary.losses}L, WR ${escapeMarkdownV2(formatPercent(winRate).replace("+", ""))}\\)`,
    `Fees: ${escapeMarkdownV2(formatUsd(summary.fees))}`,
    `Max DD: ${escapeMarkdownV2(formatPercent(summary.maxDrawdownPct))}`
  ].join("\n");
}

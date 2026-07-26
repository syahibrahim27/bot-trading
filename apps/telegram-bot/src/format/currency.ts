const markdownV2Specials = /[_*[\]()~`>#+\-=|{}.!\\]/g;

export function escapeMarkdownV2(value: unknown): string {
  return String(value).replace(markdownV2Specials, (match) => `\\${match}`);
}

export function formatNumber(value: number, fractionDigits = 2): string {
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: fractionDigits,
    maximumFractionDigits: fractionDigits
  }).format(value);
}

export function formatUsd(value: number): string {
  return `${formatNumber(value, 2)} USDT`;
}

export function formatQty(value: number): string {
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 8
  }).format(value);
}

export function formatPercent(value: number): string {
  return `${value >= 0 ? "+" : ""}${formatNumber(value, 2)}%`;
}

export function signedUsd(value: number): string {
  return `${value >= 0 ? "+" : "-"}${formatUsd(Math.abs(value))}`;
}

export function pnlEmoji(value: number): string {
  if (value > 0) return "🟢";
  if (value < 0) return "🔴";
  return "⚪";
}

export function formatHoldDuration(value: string | number | undefined): string {
  if (value === undefined) return "n/a";
  if (typeof value === "string") return value;

  const totalMinutes = Math.max(0, Math.round(value / 60_000));
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;

  if (hours === 0) return `${minutes}m`;
  if (minutes === 0) return `${hours}h`;
  return `${hours}h${minutes}m`;
}

export function code(value: unknown): string {
  return `\`${escapeMarkdownV2(value)}\``;
}

export function bold(value: unknown): string {
  return `*${escapeMarkdownV2(value)}*`;
}

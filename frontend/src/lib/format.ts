export function formatUsd(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  if (Math.abs(value) < 0.5) {
    return "$0";
  }
  const sign = value < 0 ? "-" : "";
  const mag = Math.abs(value);
  if (mag >= 1e12) return `${sign}$${(mag / 1e12).toFixed(2)}T`;
  if (mag >= 1e9) return `${sign}$${(mag / 1e9).toFixed(2)}B`;
  if (mag >= 1e6) return `${sign}$${(mag / 1e6).toFixed(2)}M`;
  if (mag >= 1e3) return `${sign}$${(mag / 1e3).toFixed(2)}K`;
  return `${sign}$${Math.round(mag).toLocaleString("en-US")}`;
}

export function formatPct(ratio: number | null | undefined): string {
  if (ratio === null || ratio === undefined || !Number.isFinite(ratio)) {
    return "—";
  }
  const pct = ratio * 100.0;
  if (Math.abs(pct) < 0.005) {
    return "0.00%";
  }
  return `${pct.toFixed(2)}%`;
}

export function formatUtc(value: string | null | undefined): string {
  if (!value || !value.trim()) {
    return "—";
  }
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) {
    return "—";
  }
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${dt.getUTCFullYear()}-${pad(dt.getUTCMonth() + 1)}-${pad(dt.getUTCDate())} ${pad(
    dt.getUTCHours()
  )}:${pad(dt.getUTCMinutes())} UTC`;
}

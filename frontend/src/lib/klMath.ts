import type { CompanySnapshot, FieldProvenance } from "../api/types";
import { formatPct, formatUsd } from "./format";

export interface KLMathRow {
  label: string;
  symbol: string;
  formatted: string;
  tier: FieldProvenance["source_tier"] | "derived";
  detail: string;
  negativeHighlight: boolean;
}

export function buildKLMathRows(snapshot: CompanySnapshot): KLMathRow[] {
  const { fields, kl } = snapshot;
  const prov = fields.provenance ?? {};

  const row = (
    label: string,
    symbol: string,
    val: number | null,
    key: string | null,
    isPct = false
  ): KLMathRow => {
    const p = key ? prov[key] : undefined;
    return {
      label,
      symbol,
      formatted: isPct ? formatPct(val) : formatUsd(val),
      tier: p ? p.source_tier : "derived",
      detail: p ? p.detail : "Computed from extracted TTM components",
      negativeHighlight: val !== null && val < 0,
    };
  };

  return [
    row("Revenue (TTM)", "Rev", kl.revenue, "revenue"),
    row("GAAP Net Income", "Π_GAAP", kl.net_income, "net_income"),
    row("GAAP Operating Income", "OI", kl.operating_income, "operating_income"),
    row("Operating Margin", "OI / Rev", kl.operating_margin, null, true),
    row("Operating Cash Flow", "OCF", kl.operating_cash_flow, "operating_cash_flow"),
    row("Capital Expenditures", "I_i (CapEx)", kl.capex, "capital_expenditure"),
    row("Depreciation & Amortization", "D&A", kl.depreciation_amortization, "depreciation_amortization"),
    row("Net Investment", "CapEx - D&A", kl.net_investment, null),
    row("R&D Expense", "R&D", kl.rd_expense, "rd_expense"),
    row("Free Cash Flow (Computed)", "OCF - CapEx", kl.fcf_computed, null),
    row("Dividends Paid", "Div", kl.dividends_paid, "dividends_paid"),
    row("Share Repurchases", "Buybacks", kl.share_repurchases, "share_repurchases"),
    row("Total Distributions", "D_i = Div + BB", kl.distributions, null),
    row("Kalecki–Levy Net Balance", "OCF - CapEx - D_i", kl.kl_net_balance, null),
  ];
}

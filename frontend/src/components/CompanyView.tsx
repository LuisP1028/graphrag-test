import type { ReactNode } from "react";
import type { CompanySnapshot } from "../api/types";
import { formatUtc } from "../lib/format";
import { buildKLMathRows } from "../lib/klMath";
import { Badge } from "./common";

function renderMathSymbol(symbol: string): ReactNode {
  switch (symbol) {
    case "Π_GAAP":
      return (
        <>
          Π<sub>GAAP</sub>
        </>
      );
    case "I_i (CapEx)":
      return (
        <>
          I<sub>i</sub> (CapEx)
        </>
      );
    case "D_i = Div + BB":
      return (
        <>
          D<sub>i</sub> = Div + BB
        </>
      );
    case "OCF - CapEx - D_i":
      return (
        <>
          OCF − CapEx − D<sub>i</sub>
        </>
      );
    case "OCF - CapEx":
      return "OCF − CapEx";
    case "CapEx - D&A":
      return "CapEx − D&A";
    default:
      return symbol;
  }
}

export function CompanyView({ snapshot }: { snapshot: CompanySnapshot }) {
  const { classification, fields } = snapshot;
  const rows = buildKLMathRows(snapshot);

  return (
    <div className="company-view" data-testid="company-view">
      <div className="company-badges">
        {classification.gaap_unprofitable === true ? (
          <Badge tone="rose">GAAP Unprofitable</Badge>
        ) : classification.gaap_unprofitable === false ? (
          <Badge tone="success">GAAP Profitable</Badge>
        ) : (
          <Badge tone="neutral">GAAP Indeterminate</Badge>
        )}

        {classification.kl_cash_burner === true ? (
          <Badge tone="amber">KL Cash Burner (FCF &lt; 0)</Badge>
        ) : classification.kl_distribution_dissaver === true ? (
          <Badge tone="amber">KL Distribution Dissaver</Badge>
        ) : classification.kl_flow_negative === false ? (
          <Badge tone="success">KL Net Saver</Badge>
        ) : (
          <Badge tone="neutral">KL Indeterminate</Badge>
        )}

        {snapshot.is_stale ? <Badge tone="amber">Carried Forward (Stale)</Badge> : null}
      </div>

      <p className="company-rationale">{snapshot.ai_rationale}</p>

      <div className="provenance-strip">
        <span>Sector: {snapshot.gics_sector}</span>
        <span>Role: {snapshot.primary_role}</span>
        <span>Period End: {fields.fiscal_period_end ?? "—"}</span>
        <span>Source: {fields.data_source}</span>
        <span>Fetched: {formatUtc(snapshot.fetched_at)}</span>
      </div>

      {classification.indeterminate_reasons.length > 0 ? (
        <div className="indeterminate-alert" role="note">
          <strong>Missing / Indeterminate Inputs:</strong>{" "}
          {classification.indeterminate_reasons.join(", ")}
        </div>
      ) : null}

      <table className="kl-math-table">
        <thead>
          <tr>
            <th>Component</th>
            <th>Symbol</th>
            <th>Value</th>
            <th>Tier</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} title={r.detail}>
              <td>{r.label}</td>
              <td>
                <code className="symbol-pill">{renderMathSymbol(r.symbol)}</code>
              </td>
              <td className={r.negativeHighlight ? "num-neg" : "num-pos"}>{r.formatted}</td>
              <td>
                <span className="tier-pill">{r.tier}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

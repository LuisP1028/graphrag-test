import { useState } from "react";
import { formatIdentityEquations } from "../lib/latex";
import { useAppStore } from "../state/store";

export function EquationPanel() {
  const [expanded, setExpanded] = useState(false);
  const methodology = useAppStore((s) => s.methodology);
  const eq = formatIdentityEquations();

  return (
    <section className="equation-panel" data-testid="equation-panel">
      <div className="equation-strip">
        <div className="equation-formulas">
          <div className="equation-item" title={eq.macro}>
            <span className="equation-tag">Macro Identity</span>
            <code className="math-code">
              Π<sub>macro</sub> = I + D − S<sub>h</sub> − S<sub>g</sub> − S<sub>f</sub>
            </code>
          </div>
          <div className="equation-item" title={eq.firm}>
            <span className="equation-tag">Firm KL Balance</span>
            <code className="math-code">
              KL Net Balance<sub>i</sub> = OCF<sub>i</sub> − CapEx<sub>i</sub> − D<sub>i</sub> = FCF
              <sub>i</sub> − D<sub>i</sub>
            </code>
          </div>
        </div>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          aria-expanded={expanded}
          onClick={() => setExpanded((v) => !v)}
        >
          {expanded ? "Hide Methodology" : "Methodology & Missing-Data Rules"}
        </button>
      </div>

      {expanded && methodology ? (
        <div className="equation-details">
          <p className="equation-note">{methodology.identity_note}</p>
          <div className="equation-grid">
            <div>
              <h4>Firm-Level Flow Mapping</h4>
              <ul>
                {methodology.firm_mapping.map((item) => (
                  <li key={item.metric}>
                    <strong>{item.metric}:</strong> <code>{item.formula}</code> — {item.role}
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <h4>Dual Unprofitability Lenses</h4>
              <ul>
                {methodology.lenses.map((lens) => (
                  <li key={lens.id}>
                    <strong>{lens.label}:</strong> <code>{lens.criterion}</code> — {lens.meaning}
                  </li>
                ))}
              </ul>
              <h4>4-Tier Missing-Data Policy</h4>
              <ul>
                {methodology.missing_data_policy.map((tier) => (
                  <li key={tier.tier}>
                    <code>{tier.tier}</code>: {tier.rule}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}

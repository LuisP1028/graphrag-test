import { describe, expect, it } from "vitest";
import golden from "../../../../backend/tests/fixtures/format_golden.json";
import type { GraphEdgeDTO, GraphNodeDTO } from "../../api/types";
import { parseAnswerSegments } from "../citations";
import { ALL_LEGEND_SWATCHES, classifyCompanyVisual } from "../encoding";
import { applyFilters } from "../filters";
import { formatPct, formatUsd, formatUtc } from "../format";
import { computeConstellationLayout } from "../seedLayout";

describe("canonical formatters match backend golden fixture", () => {
  it("formats USD values identically", () => {
    for (const c of golden.usd) {
      expect(formatUsd(c.input)).toBe(c.expected);
    }
  });
  it("formats percentages identically", () => {
    for (const c of golden.pct) {
      expect(formatPct(c.input)).toBe(c.expected);
    }
  });
  it("formats UTC timestamps identically", () => {
    for (const c of golden.utc) {
      expect(formatUtc(c.input)).toBe(c.expected);
    }
  });
});

describe("parseAnswerSegments", () => {
  it("extracts canonical citation chips and highlights ungrounded numbers", () => {
    const segs = parseAnswerSegments(
      "Intel has Net Income -$12.03B [T:INTC] while fake figure is $99.99B [A:comparison].",
      ["USD:+99.99B"]
    );
    expect(segs).toEqual([
      { kind: "text", text: "Intel has Net Income -$12.03B " },
      { kind: "cite", citeId: "T:INTC" },
      { kind: "text", text: " while fake figure is " },
      { kind: "ungrounded", text: "$99.99B" },
      { kind: "text", text: " " },
      { kind: "cite", citeId: "A:comparison" },
      { kind: "text", text: "." },
    ]);
  });
});

describe("encoding, filters, and constellation layout", () => {
  const sampleNodes: GraphNodeDTO[] = [
    {
      id: "klterm:I",
      node_type: "KaleckiLevyTerm",
      label: "I",
      ticker: null,
      primary_role: null,
      gics_sector: null,
      primary_regime: null,
      regimes: [],
      gaap_unprofitable: null,
      kl_flow_negative: null,
      kl_cash_burner: null,
      kl_distribution_dissaver: null,
      profitable_net_saver: null,
      net_income: null,
      operating_income: null,
      capex: null,
      fcf_computed: null,
      distributions: null,
      kl_net_balance: null,
      fiscal_period_end: null,
      data_source: null,
      is_stale: false,
      description: "",
    },
    {
      id: "role:ai_semiconductors",
      node_type: "AIRole",
      label: "AI Semiconductors",
      ticker: null,
      primary_role: "ai_semiconductors",
      gics_sector: null,
      primary_regime: null,
      regimes: [],
      gaap_unprofitable: null,
      kl_flow_negative: null,
      kl_cash_burner: null,
      kl_distribution_dissaver: null,
      profitable_net_saver: null,
      net_income: null,
      operating_income: null,
      capex: null,
      fcf_computed: null,
      distributions: null,
      kl_net_balance: null,
      fiscal_period_end: null,
      data_source: null,
      is_stale: false,
      description: "",
    },
    {
      id: "company:INTC",
      node_type: "Company",
      label: "Intel Corporation",
      ticker: "INTC",
      primary_role: "ai_semiconductors",
      gics_sector: "Information Technology",
      primary_regime: "gaap_unprofitable",
      regimes: ["gaap_unprofitable"],
      gaap_unprofitable: true,
      kl_flow_negative: false,
      kl_cash_burner: false,
      kl_distribution_dissaver: false,
      profitable_net_saver: false,
      net_income: -12e9,
      operating_income: -2e9,
      capex: 15e9,
      fcf_computed: 3e9,
      distributions: 0,
      kl_net_balance: 3e9,
      fiscal_period_end: "2026-09-30",
      data_source: "yfinance",
      is_stale: false,
      description: "",
    },
    {
      id: "company:ORCL",
      node_type: "Company",
      label: "Oracle Corporation",
      ticker: "ORCL",
      primary_role: "hyperscalers_cloud",
      gics_sector: "Information Technology",
      primary_regime: "kl_flow_negative",
      regimes: ["kl_flow_negative"],
      gaap_unprofitable: false,
      kl_flow_negative: true,
      kl_cash_burner: true,
      kl_distribution_dissaver: false,
      profitable_net_saver: false,
      net_income: 18e9,
      operating_income: 25e9,
      capex: 75e9,
      fcf_computed: -28e9,
      distributions: 5.9e9,
      kl_net_balance: null,
      fiscal_period_end: "2026-08-31",
      data_source: "yfinance",
      is_stale: false,
      description: "",
    },
  ];

  const sampleEdges: GraphEdgeDTO[] = [
    {
      id: "e1",
      source: "company:INTC",
      target: "role:ai_semiconductors",
      edge_type: "HAS_AI_ROLE",
      weight: null,
      label: "",
      rationale: null,
      source_url: null,
      relation: null,
      mapping: null,
    },
  ];

  it("classifies visuals and defines 9 legend swatches", () => {
    expect(ALL_LEGEND_SWATCHES).toHaveLength(9);
    expect(classifyCompanyVisual(sampleNodes[2])).toBe("gaap_unprofitable");
    expect(classifyCompanyVisual(sampleNodes[3])).toBe("kl_flow_negative");
  });

  it("filters by profitability lens and search", () => {
    const res = applyFilters(sampleNodes, sampleEdges, {
      lens: "gaap_unprofitable",
      roles: [],
      search: "",
    });
    expect(res.visibleCompanyCount).toBe(1);
    expect(res.visibleNodeIds.has("company:INTC")).toBe(true);
    expect(res.visibleNodeIds.has("company:ORCL")).toBe(false);
  });

  it("produces deterministic non-overlapping coordinates", () => {
    const pos = computeConstellationLayout(sampleNodes);
    expect(Object.keys(pos)).toHaveLength(4);
    expect(pos["company:INTC"]).not.toEqual(pos["company:ORCL"]);
  });
});

import type { EdgeType, GraphNodeDTO, NodeType } from "../api/types";

export type CompanyVisualKey =
  | "dual_unprofitable"
  | "gaap_unprofitable"
  | "kl_flow_negative"
  | "profitable_net_saver"
  | "indeterminate";

export type SwatchShape =
  | "diamond"
  | "hexagon"
  | "triangle"
  | "ellipse"
  | "round-rectangle"
  | "rectangle"
  | "pentagon"
  | "octagon"
  | "star";

export interface VisualSpec {
  key: string;
  label: string;
  shape: SwatchShape;
  fill: string;
  border: string;
  borderStyle: "solid" | "dashed";
  size: number;
}

export const COMPANY_VISUALS: Record<CompanyVisualKey, VisualSpec> = {
  dual_unprofitable: {
    key: "dual_unprofitable",
    label: "Dual Unprofitable (GAAP + KL Flow)",
    shape: "diamond",
    fill: "#dc2626",
    border: "#7f1d1d",
    borderStyle: "solid",
    size: 52,
  },
  gaap_unprofitable: {
    key: "gaap_unprofitable",
    label: "GAAP Unprofitable (NI or OI < 0)",
    shape: "hexagon",
    fill: "#e11d48",
    border: "#881337",
    borderStyle: "solid",
    size: 48,
  },
  kl_flow_negative: {
    key: "kl_flow_negative",
    label: "Kalecki–Levy Flow Negative",
    shape: "triangle",
    fill: "#d97706",
    border: "#78350f",
    borderStyle: "solid",
    size: 48,
  },
  profitable_net_saver: {
    key: "profitable_net_saver",
    label: "Profitable Net Saver",
    shape: "ellipse",
    fill: "#059669",
    border: "#064e3b",
    borderStyle: "solid",
    size: 40,
  },
  indeterminate: {
    key: "indeterminate",
    label: "Indeterminate (Missing Inputs)",
    shape: "round-rectangle",
    fill: "#64748b",
    border: "#334155",
    borderStyle: "dashed",
    size: 40,
  },
};

export const HUB_VISUALS: Record<Exclude<NodeType, "Company">, VisualSpec> = {
  AIRole: {
    key: "AIRole",
    label: "AI Role Hub",
    shape: "pentagon",
    fill: "#2563eb",
    border: "#1e3a8a",
    borderStyle: "solid",
    size: 50,
  },
  ProfitabilityRegime: {
    key: "ProfitabilityRegime",
    label: "Profitability Regime Hub",
    shape: "octagon",
    fill: "#7c3aed",
    border: "#4c1d95",
    borderStyle: "solid",
    size: 48,
  },
  KaleckiLevyTerm: {
    key: "KaleckiLevyTerm",
    label: "Kalecki–Levy Term (I, D, Π, -S)",
    shape: "star",
    fill: "#0891b2",
    border: "#164e63",
    borderStyle: "solid",
    size: 54,
  },
  Sector: {
    key: "Sector",
    label: "GICS Sector",
    shape: "rectangle",
    fill: "#475569",
    border: "#1e293b",
    borderStyle: "solid",
    size: 38,
  },
};

export function classifyCompanyVisual(node: GraphNodeDTO): CompanyVisualKey {
  if (node.gaap_unprofitable === true && node.kl_flow_negative === true) {
    return "dual_unprofitable";
  }
  if (node.gaap_unprofitable === true) {
    return "gaap_unprofitable";
  }
  if (node.kl_flow_negative === true) {
    return "kl_flow_negative";
  }
  if (node.profitable_net_saver === true) {
    return "profitable_net_saver";
  }
  return "indeterminate";
}

export function getNodeVisual(node: GraphNodeDTO): VisualSpec {
  if (node.node_type === "Company") {
    return COMPANY_VISUALS[classifyCompanyVisual(node)];
  }
  return HUB_VISUALS[node.node_type];
}

export function getEdgeStyle(edgeType: EdgeType): {
  color: string;
  lineStyle: "solid" | "dashed" | "dotted";
  width: number;
  baseOpacity: number;
} {
  switch (edgeType) {
    case "SUPPLIES_OR_DEPENDS_ON":
      return { color: "#0284c7", lineStyle: "solid", width: 2.6, baseOpacity: 0.72 };
    case "AI_ECOSYSTEM_LINK":
      return { color: "#6366f1", lineStyle: "dashed", width: 2.1, baseOpacity: 0.62 };
    case "DRIVES_KL_TERM":
      return { color: "#d97706", lineStyle: "dotted", width: 1.4, baseOpacity: 0.24 };
    case "CLASSIFIED_AS":
      return { color: "#9333ea", lineStyle: "solid", width: 1.2, baseOpacity: 0.22 };
    case "HAS_AI_ROLE":
      return { color: "#3b82f6", lineStyle: "solid", width: 1.2, baseOpacity: 0.22 };
    case "OPERATES_IN_SECTOR":
    default:
      return { color: "#94a3b8", lineStyle: "solid", width: 1.0, baseOpacity: 0.18 };
  }
}

export interface EdgeLegendSpec {
  edgeType: EdgeType;
  label: string;
  color: string;
  lineStyle: "solid" | "dashed" | "dotted";
}

export const EDGE_LEGEND_ITEMS: EdgeLegendSpec[] = [
  { edgeType: "SUPPLIES_OR_DEPENDS_ON", label: "Supply / Depends On", color: "#0284c7", lineStyle: "solid" },
  { edgeType: "AI_ECOSYSTEM_LINK", label: "AI Ecosystem Link", color: "#6366f1", lineStyle: "dashed" },
  { edgeType: "DRIVES_KL_TERM", label: "Drives KL Term", color: "#d97706", lineStyle: "dotted" },
  { edgeType: "CLASSIFIED_AS", label: "Regime Class", color: "#9333ea", lineStyle: "solid" },
  { edgeType: "HAS_AI_ROLE", label: "AI Role", color: "#3b82f6", lineStyle: "solid" },
  { edgeType: "OPERATES_IN_SECTOR", label: "GICS Sector", color: "#94a3b8", lineStyle: "solid" },
];

export const ALL_LEGEND_SWATCHES: VisualSpec[] = [
  COMPANY_VISUALS.dual_unprofitable,
  COMPANY_VISUALS.gaap_unprofitable,
  COMPANY_VISUALS.kl_flow_negative,
  COMPANY_VISUALS.profitable_net_saver,
  COMPANY_VISUALS.indeterminate,
  HUB_VISUALS.AIRole,
  HUB_VISUALS.ProfitabilityRegime,
  HUB_VISUALS.KaleckiLevyTerm,
  HUB_VISUALS.Sector,
];

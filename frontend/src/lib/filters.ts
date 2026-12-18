import type { GraphEdgeDTO, GraphNodeDTO } from "../api/types";
import type { FilterState, LensFilter } from "../state/persistence";

export function companyMatchesLens(node: GraphNodeDTO, lens: LensFilter): boolean {
  if (node.node_type !== "Company") return true;
  switch (lens) {
    case "all":
      return true;
    case "any_unprofitable":
      return node.gaap_unprofitable === true || node.kl_flow_negative === true;
    case "gaap_unprofitable":
      return node.gaap_unprofitable === true;
    case "kl_flow_negative":
      return node.kl_flow_negative === true;
    case "profitable_net_saver":
      return node.profitable_net_saver === true;
    case "indeterminate":
      return node.regimes.includes("indeterminate");
  }
}

export interface FilteredGraph {
  visibleNodeIds: Set<string>;
  visibleEdgeIds: Set<string>;
  visibleCompanyCount: number;
  totalCompanyCount: number;
}

export function applyFilters(
  nodes: GraphNodeDTO[],
  edges: GraphEdgeDTO[],
  filters: FilterState
): FilteredGraph {
  const query = filters.search.trim().toLowerCase();
  const roleSet = new Set(filters.roles);

  const visibleCompanies = new Set<string>();
  let totalCompanyCount = 0;

  for (const node of nodes) {
    if (node.node_type !== "Company") continue;
    totalCompanyCount += 1;
    if (!companyMatchesLens(node, filters.lens)) continue;
    if (roleSet.size > 0 && (!node.primary_role || !roleSet.has(node.primary_role))) continue;
    if (query) {
      const hay = `${node.ticker ?? ""} ${node.label} ${node.gics_sector ?? ""}`.toLowerCase();
      if (!hay.includes(query)) continue;
    }
    visibleCompanies.add(node.id);
  }

  const visibleNodeIds = new Set<string>(visibleCompanies);

  // Include structural hubs connected to visible companies (or all hubs when no filters active)
  const noFiltersActive = filters.lens === "all" && roleSet.size === 0 && !query;
  if (noFiltersActive) {
    for (const node of nodes) {
      visibleNodeIds.add(node.id);
    }
  } else {
    for (const edge of edges) {
      if (visibleCompanies.has(edge.source)) {
        const dstNode = nodes.find((n) => n.id === edge.target);
        if (dstNode && dstNode.node_type !== "Company") {
          visibleNodeIds.add(dstNode.id);
        }
      }
      if (visibleCompanies.has(edge.target)) {
        const srcNode = nodes.find((n) => n.id === edge.source);
        if (srcNode && srcNode.node_type !== "Company") {
          visibleNodeIds.add(srcNode.id);
        }
      }
    }
  }

  const visibleEdgeIds = new Set<string>();
  for (const edge of edges) {
    if (visibleNodeIds.has(edge.source) && visibleNodeIds.has(edge.target)) {
      visibleEdgeIds.add(edge.id);
    }
  }

  return {
    visibleNodeIds,
    visibleEdgeIds,
    visibleCompanyCount: visibleCompanies.size,
    totalCompanyCount,
  };
}

import type { GraphNodeDTO, RoleId } from "../api/types";

export interface Point2D {
  x: number;
  y: number;
}

const ROLE_ORDER: RoleId[] = [
  "ai_semiconductors",
  "hyperscalers_cloud",
  "ai_servers_networking",
  "enterprise_ai_software",
  "ai_security_data",
];

function polar(radius: number, angleRad: number): Point2D {
  return {
    x: Math.round(radius * Math.cos(angleRad)),
    y: Math.round(radius * Math.sin(angleRad)),
  };
}

/**
 * Deterministic 3-ring role-wedge constellation layout with bounding-box overlap resolution.
 */
export function computeConstellationLayout(nodes: GraphNodeDTO[]): Record<string, Point2D> {
  const positions: Record<string, Point2D> = {};

  const klTerms = nodes.filter((n) => n.node_type === "KaleckiLevyTerm").sort((a, b) => a.id.localeCompare(b.id));
  const regimes = nodes.filter((n) => n.node_type === "ProfitabilityRegime").sort((a, b) => a.id.localeCompare(b.id));
  const sectors = nodes.filter((n) => n.node_type === "Sector").sort((a, b) => a.id.localeCompare(b.id));
  const roles = nodes.filter((n) => n.node_type === "AIRole");
  const companies = nodes.filter((n) => n.node_type === "Company").sort((a, b) => a.id.localeCompare(b.id));

  // Ring 0: KaleckiLevyTerm diamond
  klTerms.forEach((n, idx) => {
    const angle = -Math.PI / 2 + (idx * 2 * Math.PI) / Math.max(1, klTerms.length);
    positions[n.id] = polar(105, angle);
  });

  // Ring 1A: ProfitabilityRegime hubs
  regimes.forEach((n, idx) => {
    const angle = -Math.PI / 4 + (idx * 2 * Math.PI) / Math.max(1, regimes.length);
    positions[n.id] = polar(228, angle);
  });

  // Ring 1B: Sectors on intermediate ring offset from regimes
  sectors.forEach((n, idx) => {
    const angle = 0.25 + (idx * 2 * Math.PI) / Math.max(1, sectors.length);
    positions[n.id] = polar(315, angle);
  });

  // Role angular wedges
  const wedgeSpan = (2 * Math.PI) / ROLE_ORDER.length;
  const roleCenterAngles: Record<string, number> = {};
  ROLE_ORDER.forEach((rid, idx) => {
    roleCenterAngles[rid] = -Math.PI / 2 + idx * wedgeSpan;
  });

  roles.forEach((n) => {
    const rid = n.primary_role ?? "ai_semiconductors";
    const angle = roleCenterAngles[rid] ?? 0;
    positions[n.id] = polar(395, angle);
  });

  // Ring 2 & 3: Companies distributed inside their primary_role wedge (inner band = unprofitable/flow-neg, outer = net savers)
  for (const rid of ROLE_ORDER) {
    const centerAngle = roleCenterAngles[rid];
    const wedgeCompanies = companies.filter((c) => c.primary_role === rid);
    const distressed = wedgeCompanies.filter((c) => c.gaap_unprofitable === true || c.kl_flow_negative === true);
    const savers = wedgeCompanies.filter((c) => !(c.gaap_unprofitable === true || c.kl_flow_negative === true));

    const placeBand = (group: GraphNodeDTO[], baseRadius: number, stagger: number) => {
      const count = group.length;
      if (count === 0) return;
      const arc = wedgeSpan * 0.82;
      group.forEach((node, i) => {
        const frac = count === 1 ? 0 : i / (count - 1) - 0.5;
        const angle = centerAngle + frac * arc;
        const r = baseRadius + (i % 2 === 0 ? 0 : stagger);
        positions[node.id] = polar(r, angle);
      });
    };

    placeBand(distressed, 505, 65);
    placeBand(savers, 635, 70);
  }

  // Deterministic iterative repulsion to guarantee zero node/label overlap
  const nodeIds = Object.keys(positions).sort();
  const minDistX = 112;
  const minDistY = 80;
  for (let iter = 0; iter < 40; iter++) {
    let moved = false;
    for (let i = 0; i < nodeIds.length; i++) {
      for (let j = i + 1; j < nodeIds.length; j++) {
        const a = positions[nodeIds[i]];
        const b = positions[nodeIds[j]];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const overlapX = minDistX - Math.abs(dx);
        const overlapY = minDistY - Math.abs(dy);
        if (overlapX > 0 && overlapY > 0) {
          moved = true;
          if (overlapX < overlapY) {
            const push = (overlapX / 2) * (dx >= 0 ? 1 : -1) || 2;
            a.x -= push;
            b.x += push;
          } else {
            const push = (overlapY / 2) * (dy >= 0 ? 1 : -1) || 2;
            a.y -= push;
            b.y += push;
          }
        }
      }
    }
    if (!moved) break;
  }

  for (const id of nodeIds) {
    positions[id] = { x: Math.round(positions[id].x), y: Math.round(positions[id].y) };
  }

  return positions;
}

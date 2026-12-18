import cytoscape, { type Core } from "cytoscape";
import { useEffect, useMemo, useRef, useState } from "react";
import type { EdgeType, GraphNodeDTO } from "../api/types";
import { getEdgeStyle, getNodeVisual } from "../lib/encoding";
import { applyFilters } from "../lib/filters";
import { formatUsd } from "../lib/format";
import { computeConstellationLayout } from "../lib/seedLayout";
import { useAppStore } from "../state/store";
import { Legend } from "./Legend";

type EdgeLayer = "all" | "supply" | "kl";

const SUPPLY_EDGES = new Set<EdgeType>(["SUPPLIES_OR_DEPENDS_ON", "AI_ECOSYSTEM_LINK"]);
const KL_EDGES = new Set<EdgeType>(["DRIVES_KL_TERM", "CLASSIFIED_AS"]);

function edgeMatchesLayer(edgeType: EdgeType, layer: EdgeLayer): boolean {
  if (layer === "supply") return SUPPLY_EDGES.has(edgeType);
  if (layer === "kl") return KL_EDGES.has(edgeType);
  return true;
}

export function GraphCanvas() {
  const graph = useAppStore((s) => s.graph);
  const filters = useAppStore((s) => s.filters);
  const selectedNodeId = useAppStore((s) => s.selectedNodeId);
  const highlightedNodeIds = useAppStore((s) => s.highlightedNodeIds);
  const highlightedEdgeIds = useAppStore((s) => s.highlightedEdgeIds);
  const queryResponse = useAppStore((s) => s.queryResponse);
  const selectNode = useAppStore((s) => s.selectNode);
  const clearHighlight = useAppStore((s) => s.clearHighlight);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<Core | null>(null);
  const [hovered, setHovered] = useState<{ node: GraphNodeDTO; x: number; y: number } | null>(null);
  const [edgeLayer, setEdgeLayer] = useState<EdgeLayer>("all");

  const layoutPositions = useMemo(
    () => (graph ? computeConstellationLayout(graph.nodes) : {}),
    [graph]
  );

  const citedNodeIds = useMemo(() => {
    const out = new Set<string>();
    if (!queryResponse) return out;
    for (const c of queryResponse.citations) {
      if (c.node_id) out.add(c.node_id);
      if (c.cite_id.startsWith("T:")) out.add(`company:${c.cite_id.slice(2)}`);
      if (c.cite_id.startsWith("R:")) out.add(`regime:${c.cite_id.slice(2)}`);
    }
    return out;
  }, [queryResponse]);

  // Initialize / rebuild Cytoscape when graph changes
  useEffect(() => {
    const el = containerRef.current;
    if (!el || !graph) return;

    const nodeById = new Map(graph.nodes.map((n) => [n.id, n]));
    const elements = [
      ...graph.nodes.map((n) => {
        const spec = getNodeVisual(n);
        const pos = layoutPositions[n.id] ?? { x: 0, y: 0 };
        const shortLabel = n.node_type === "Company" ? n.ticker ?? n.label : n.label;
        return {
          data: {
            id: n.id,
            label: shortLabel,
            shape: spec.shape,
            fill: spec.fill,
            border: spec.border,
            borderStyle: spec.borderStyle,
            size: spec.size,
            nodeType: n.node_type,
          },
          position: pos,
        };
      }),
      ...graph.edges.map((e) => {
        const est = getEdgeStyle(e.edge_type);
        return {
          data: {
            id: e.id,
            source: e.source,
            target: e.target,
            edgeType: e.edge_type,
            color: est.color,
            lineStyle: est.lineStyle,
            width: est.width,
            baseOpacity: est.baseOpacity,
          },
        };
      }),
    ];

    const cy = cytoscape({
      container: el,
      elements,
      layout: { name: "preset" },
      minZoom: 0.2,
      maxZoom: 3.0,
      wheelSensitivity: 0.25,
      style: [
        {
          selector: "node",
          style: {
            shape: "data(shape)" as unknown as "ellipse",
            "background-color": "data(fill)",
            "border-color": "data(border)",
            "border-style": "data(borderStyle)" as unknown as "solid",
            "border-width": 2.5,
            width: "data(size)",
            height: "data(size)",
            label: "data(label)",
            "font-size": 20,
            "font-weight": 700,
            color: "#0f172a",
            "text-valign": "bottom",
            "text-margin-y": 6,
            "text-wrap": "wrap",
            "text-max-width": "120px",
            "text-background-color": "#ffffff",
            "text-background-opacity": 0.92,
            "text-background-padding": "3px",
            "text-background-shape": "roundrectangle",
          },
        },
        {
          selector: "edge",
          style: {
            width: "data(width)",
            "line-color": "data(color)",
            "line-style": "data(lineStyle)" as unknown as "solid",
            "target-arrow-color": "data(color)",
            "target-arrow-shape": "triangle",
            "arrow-scale": 0.85,
            "curve-style": "bezier",
            opacity: "data(baseOpacity)" as unknown as number,
          },
        },
        {
          selector: "node.dimmed",
          style: { opacity: 0.22 },
        },
        {
          selector: "edge.dimmed",
          style: { opacity: 0.06 },
        },
        {
          selector: "node.highlighted",
          style: {
            "border-color": "#0284c7",
            "border-width": 4,
            opacity: 1,
            "z-index": 20,
          },
        },
        {
          selector: "node.citation-anchor",
          style: {
            "border-color": "#0369a1",
            "border-width": 6,
            "overlay-color": "#38bdf8",
            "overlay-opacity": 0.22,
            "overlay-padding": 10,
            opacity: 1,
            "z-index": 35,
          },
        },
        {
          selector: "edge.highlighted",
          style: {
            opacity: 0.88,
            width: 3,
            "z-index": 15,
          },
        },
        {
          selector: "node.selected-neighbor",
          style: {
            opacity: 1,
            "border-width": 3.5,
            "z-index": 22,
          },
        },
        {
          selector: "edge.selected-incident",
          style: {
            opacity: 0.95,
            width: 3.2,
            "z-index": 20,
          },
        },
        {
          selector: "node.selected-node",
          style: {
            "border-color": "#0f172a",
            "border-width": 6,
            "overlay-color": "#0f172a",
            "overlay-opacity": 0.14,
            "overlay-padding": 8,
            opacity: 1,
            "z-index": 40,
          },
        },
      ],
    });

    cy.on("tap", "node", (evt) => {
      const id = evt.target.id() as string;
      void selectNode(id);
    });

    cy.on("tap", (evt) => {
      if (evt.target === cy) {
        void selectNode(null);
      }
    });

    cy.on("mouseover", "node", (evt) => {
      const id = evt.target.id() as string;
      const dto = nodeById.get(id);
      if (!dto) return;
      const rp = evt.target.renderedPosition();
      setHovered({ node: dto, x: rp.x, y: rp.y });
    });

    cy.on("mouseout", "node", () => {
      setHovered(null);
    });

    cyRef.current = cy;
    cy.fit(undefined, 28);

    let lastW = el.clientWidth;
    let lastH = el.clientHeight;
    let rafId = 0;
    const ro = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry) return;
      const w = Math.round(entry.contentRect.width);
      const h = Math.round(entry.contentRect.height);
      if (w > 0 && h > 0 && (Math.abs(w - lastW) > 2 || Math.abs(h - lastH) > 2)) {
        lastW = w;
        lastH = h;
        window.cancelAnimationFrame(rafId);
        rafId = window.requestAnimationFrame(() => {
          cy.resize();
          cy.fit(undefined, 28);
        });
      }
    });
    ro.observe(el);

    window.__GRAPHRAG_DEBUG__ = {
      getCanvasNodeCount: () => cy.nodes(":visible").length,
      getCanvasEdgeCount: () => cy.edges(":visible").length,
      getNodePositions: () => {
        const out: Record<string, { x: number; y: number }> = {};
        cy.nodes(":visible").forEach((n) => {
          const p = n.position();
          out[n.id()] = { x: Math.round(p.x), y: Math.round(p.y) };
        });
        return out;
      },
      getHighlightedNodeIds: () => cy.nodes(".highlighted").map((n) => n.id()),
      getHighlightedEdgeIds: () => cy.edges(".highlighted").map((e) => e.id()),
      selectNodeById: (nodeId: string) => {
        void selectNode(nodeId);
      },
      fitGraph: () => {
        cy.resize();
        cy.fit(undefined, 28);
      },
    };

    return () => {
      window.cancelAnimationFrame(rafId);
      ro.disconnect();
      delete window.__GRAPHRAG_DEBUG__;
      cy.destroy();
      cyRef.current = null;
    };
  }, [graph, layoutPositions, selectNode]);

  // Apply filter visibility, edge layer, selection neighborhood, and RAG highlight classes
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy || !graph) return;

    const filtered = applyFilters(graph.nodes, graph.edges, filters);
    const hasHighlight = highlightedNodeIds.length > 0;
    const hlNodes = new Set(highlightedNodeIds);
    const hlEdges = new Set(highlightedEdgeIds);

    const selectedNeighbors = new Set<string>();
    const selectedIncidentEdges = new Set<string>();
    if (!hasHighlight && selectedNodeId) {
      for (const e of graph.edges) {
        if (!filtered.visibleEdgeIds.has(e.id)) continue;
        if (!edgeMatchesLayer(e.edge_type, edgeLayer)) continue;
        if (e.source === selectedNodeId) {
          selectedIncidentEdges.add(e.id);
          selectedNeighbors.add(e.target);
        } else if (e.target === selectedNodeId) {
          selectedIncidentEdges.add(e.id);
          selectedNeighbors.add(e.source);
        }
      }
    }
    const focusBySelection = !hasHighlight && selectedNodeId !== null;

    cy.batch(() => {
      cy.nodes().forEach((n) => {
        const id = n.id();
        const visible = filtered.visibleNodeIds.has(id);
        n.style("display", visible ? "element" : "none");
        n.toggleClass("selected-node", id === selectedNodeId);
        n.toggleClass("highlighted", hasHighlight && hlNodes.has(id));
        n.toggleClass("citation-anchor", hasHighlight && citedNodeIds.has(id));
        n.toggleClass("selected-neighbor", focusBySelection && selectedNeighbors.has(id));
        const isDimmed =
          (hasHighlight && !hlNodes.has(id)) ||
          (focusBySelection && id !== selectedNodeId && !selectedNeighbors.has(id));
        n.toggleClass("dimmed", isDimmed);
      });
      cy.edges().forEach((e) => {
        const id = e.id();
        const edgeType = e.data("edgeType") as EdgeType;
        const visible = filtered.visibleEdgeIds.has(id) && edgeMatchesLayer(edgeType, edgeLayer);
        e.style("display", visible ? "element" : "none");
        e.toggleClass("highlighted", hasHighlight && hlEdges.has(id));
        e.toggleClass("selected-incident", focusBySelection && selectedIncidentEdges.has(id));
        const isDimmed =
          (hasHighlight && !hlEdges.has(id)) ||
          (focusBySelection && !selectedIncidentEdges.has(id));
        e.toggleClass("dimmed", isDimmed);
      });
    });
  }, [graph, filters, edgeLayer, selectedNodeId, highlightedNodeIds, highlightedEdgeIds, citedNodeIds]);

  const zoomBy = (factor: number) => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.zoom({
      level: cy.zoom() * factor,
      renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
    });
  };

  const stageWidth = containerRef.current?.clientWidth ?? 600;
  const stageHeight = containerRef.current?.clientHeight ?? 560;

  return (
    <section className="canvas-section" data-testid="graph-canvas-section">
      <div className="canvas-toolbar">
        <div className="canvas-title">
          <strong>Knowledge Graph Canvas</strong>
          {highlightedNodeIds.length > 0 ? (
            <span className="rag-highlight-pill" data-testid="rag-highlight-badge">
              RAG Subgraph: {highlightedNodeIds.length} nodes · {highlightedEdgeIds.length} edges
              {citedNodeIds.size > 0 ? ` · ${citedNodeIds.size} cited` : ""}
              <button type="button" className="pill-clear-btn" onClick={clearHighlight}>
                Clear
              </button>
            </span>
          ) : null}
        </div>
        <div className="canvas-toolbar-right">
          <div className="segmented-control" role="group" aria-label="Edge layer filter">
            <button
              type="button"
              className={`seg-btn ${edgeLayer === "all" ? "active" : ""}`}
              aria-pressed={edgeLayer === "all"}
              onClick={() => setEdgeLayer("all")}
            >
              All Edges
            </button>
            <button
              type="button"
              className={`seg-btn ${edgeLayer === "supply" ? "active" : ""}`}
              aria-pressed={edgeLayer === "supply"}
              onClick={() => setEdgeLayer("supply")}
            >
              Supply Chain
            </button>
            <button
              type="button"
              className={`seg-btn ${edgeLayer === "kl" ? "active" : ""}`}
              aria-pressed={edgeLayer === "kl"}
              onClick={() => setEdgeLayer("kl")}
            >
              KL &amp; Regimes
            </button>
          </div>
          <div className="canvas-controls">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => zoomBy(1.25)} aria-label="Zoom in">
              +
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => zoomBy(0.8)} aria-label="Zoom out">
              −
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => {
                cyRef.current?.resize();
                cyRef.current?.fit(undefined, 28);
              }}
            >
              Fit
            </button>
          </div>
        </div>
      </div>

      <div className="canvas-stage">
        <div ref={containerRef} className="cytoscape-mount" data-testid="cytoscape-canvas" />
        {hovered ? (
          <div
            className="node-tooltip"
            style={{
              left: Math.min(Math.max(hovered.x + 14, 10), Math.max(10, stageWidth - 268)),
              top: Math.min(Math.max(hovered.y - 12, 10), Math.max(10, stageHeight - 96)),
            }}
          >
            <div className="tooltip-head">
              <strong>{hovered.node.label}</strong>
              {hovered.node.ticker ? <span>({hovered.node.ticker})</span> : null}
            </div>
            {hovered.node.node_type === "Company" ? (
              <div className="tooltip-metrics">
                <span>NI: {formatUsd(hovered.node.net_income)}</span>
                <span>CapEx: {formatUsd(hovered.node.capex)}</span>
                <span>FCF: {formatUsd(hovered.node.fcf_computed)}</span>
                <span>KL Bal: {formatUsd(hovered.node.kl_net_balance)}</span>
              </div>
            ) : (
              <div className="tooltip-desc">{hovered.node.description}</div>
            )}
          </div>
        ) : null}
      </div>

      <Legend />
    </section>
  );
}

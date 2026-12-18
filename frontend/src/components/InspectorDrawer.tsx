import { useAppStore } from "../state/store";
import { CompanyView } from "./CompanyView";
import { ErrorPanel } from "./ErrorPanel";
import { Badge, Spinner } from "./common";

export function InspectorDrawer() {
  const selectedNodeId = useAppStore((s) => s.selectedNodeId);
  const selectedDetail = useAppStore((s) => s.selectedDetail);
  const detailLoading = useAppStore((s) => s.detailLoading);
  const detailError = useAppStore((s) => s.detailError);
  const selectNode = useAppStore((s) => s.selectNode);

  return (
    <aside className="inspector-drawer" data-testid="inspector-drawer">
      <div className="panel-header">
        <h2>Node &amp; Kalecki–Levy Inspector</h2>
        {selectedNodeId ? (
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => void selectNode(null)}
          >
            Clear
          </button>
        ) : null}
      </div>

      {!selectedNodeId ? (
        <div className="inspector-empty">
          Click any node on the Knowledge Graph Canvas or any inline citation chip in a GraphRAG
          answer to inspect exact Kalecki–Levy accounting flows, provenance, and neighbors.
        </div>
      ) : detailLoading ? (
        <div className="inspector-loading">
          <Spinner label="Loading node details…" />
        </div>
      ) : detailError ? (
        <ErrorPanel
          error={detailError}
          title="Node Inspection Failed"
          onRetry={() => void selectNode(selectedNodeId)}
        />
      ) : selectedDetail ? (
        <div className="inspector-body">
          <div className="inspector-title-row">
            <div>
              <h3>{selectedDetail.node.label}</h3>
              <div className="inspector-subtitle">
                <Badge tone="info">{selectedDetail.node.node_type}</Badge>
                {selectedDetail.node.ticker ? (
                  <span className="ticker-tag">{selectedDetail.node.ticker}</span>
                ) : null}
              </div>
            </div>
          </div>

          {selectedDetail.snapshot ? (
            <CompanyView snapshot={selectedDetail.snapshot} />
          ) : (
            <p className="node-desc">{selectedDetail.node.description || selectedDetail.verbalization}</p>
          )}

          <div className="neighbors-section">
            <h4>Connected Neighbors ({selectedDetail.neighbors.length})</h4>
            <ul className="neighbor-list">
              {selectedDetail.neighbors.slice(0, 20).map((nb) => (
                <li key={`${nb.edge_id}-${nb.direction}`}>
                  <button
                    type="button"
                    className="neighbor-link"
                    onClick={() => void selectNode(nb.node_id)}
                  >
                    <span className="nb-dir">{nb.direction === "outgoing" ? "→" : "←"}</span>
                    <span className="nb-type">{nb.edge_type}</span>
                    <strong className="nb-label">{nb.node_label}</strong>
                  </button>
                  {nb.rationale ? <div className="nb-rationale">{nb.rationale}</div> : null}
                </li>
              ))}
            </ul>
          </div>
        </div>
      ) : null}
    </aside>
  );
}

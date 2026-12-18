import { useEffect } from "react";
import { EmptyState } from "./components/EmptyState";
import { EquationPanel } from "./components/EquationPanel";
import { ErrorPanel } from "./components/ErrorPanel";
import { FilterBar } from "./components/FilterBar";
import { GraphCanvas } from "./components/GraphCanvas";
import { InspectorDrawer } from "./components/InspectorDrawer";
import { ModelStatus } from "./components/ModelStatus";
import { QueryConsole } from "./components/QueryConsole";
import { RefreshControl } from "./components/RefreshControl";
import { Spinner } from "./components/common";
import { formatUtc } from "./lib/format";
import { useAppStore } from "./state/store";

export default function App() {
  const bootstrap = useAppStore((s) => s.bootstrap);
  const graphStatus = useAppStore((s) => s.graphStatus);
  const graphError = useAppStore((s) => s.graphError);
  const graph = useAppStore((s) => s.graph);

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  return (
    <div className="app-shell">
      <header className="top-header">
        <div className="header-brand">
          <div className="brand-title-row">
            <h1>S&amp;P 500 AI · Kalecki–Levy Profit GraphRAG</h1>
            {graph ? (
              <span className="snapshot-pill" data-testid="snapshot-summary">
                {graph.counts.total_companies} AI Firms / {graph.sp500_count} S&amp;P 500 · Updated{" "}
                {formatUtc(graph.fetched_at)}
              </span>
            ) : null}
          </div>
          <ModelStatus />
        </div>
        <div className="header-actions">
          <RefreshControl />
        </div>
      </header>

      <main className="main-content">
        <EquationPanel />

        {graphStatus === "loading" ? (
          <div className="center-loading">
            <Spinner label="Loading S&P 500 AI knowledge graph…" />
          </div>
        ) : graphStatus === "error" && graphError ? (
          <ErrorPanel
            error={graphError}
            title="Failed to Initialize Application"
            onRetry={() => void bootstrap()}
          />
        ) : graphStatus === "empty" ? (
          <EmptyState />
        ) : (
          <>
            <FilterBar />
            <div className="workspace-grid">
              <div className="workspace-left">
                <GraphCanvas />
              </div>
              <div className="workspace-right">
                <QueryConsole />
                <InspectorDrawer />
              </div>
            </div>
          </>
        )}
      </main>
    </div>
  );
}

import { useState } from "react";
import { IS_STATIC_PAGES } from "../api/client";
import { useAppStore } from "../state/store";
import { ErrorPanel } from "./ErrorPanel";

export function RefreshControl() {
  const [confirming, setConfirming] = useState(false);
  const refreshJob = useAppStore((s) => s.refreshJob);
  const refreshError = useAppStore((s) => s.refreshError);
  const startRefresh = useAppStore((s) => s.startRefresh);

  if (IS_STATIC_PAGES) {
    return (
      <div className="refresh-control" data-testid="refresh-control">
        <span
          className="snapshot-pill"
          title="GitHub Pages hosts a pre-ingested S&P 500 AI snapshot. Run 'make start' locally for live yfinance refresh."
        >
          Static Snapshot
        </span>
      </div>
    );
  }

  const running = refreshJob?.status === "queued" || refreshJob?.status === "running";
  const pct =
    refreshJob && refreshJob.progress_total > 0
      ? Math.round((refreshJob.progress_completed / refreshJob.progress_total) * 100)
      : 0;

  return (
    <div className="refresh-control" data-testid="refresh-control">
      {running && refreshJob ? (
        <div className="refresh-progress">
          <div className="refresh-progress-label">
            Refreshing {refreshJob.progress_completed}/{refreshJob.progress_total}
            {refreshJob.current_ticker ? ` · ${refreshJob.current_ticker}` : ""}
          </div>
          <div className="progress-track">
            <div className="progress-fill" style={{ width: `${pct}%` }} />
          </div>
        </div>
      ) : confirming ? (
        <div className="refresh-confirm">
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => {
              setConfirming(false);
              void startRefresh();
            }}
          >
            Confirm Refresh
          </button>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => setConfirming(false)}
          >
            Cancel
          </button>
        </div>
      ) : (
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => setConfirming(true)}
        >
          Refresh Live Data
        </button>
      )}

      {refreshError ? (
        <div className="refresh-error-pop">
          <ErrorPanel error={refreshError} title="Live Refresh Failed" onRetry={() => void startRefresh()} />
        </div>
      ) : null}
    </div>
  );
}

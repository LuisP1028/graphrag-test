import type { ApiError } from "../api/client";

export function ErrorPanel({
  error,
  title = "Operation Failed",
  onRetry,
}: {
  error: ApiError;
  title?: string;
  onRetry?: () => void;
}) {
  return (
    <div className="error-panel" role="alert" data-testid="error-panel">
      <div className="error-panel-header">
        <strong>{title}</strong>
        <span className="error-code-pill">
          HTTP {error.status} · {error.code}
        </span>
      </div>
      <p className="error-message">{error.message}</p>
      {error.hint ? <p className="error-hint">Recovery: {error.hint}</p> : null}
      {error.diagnosticId ? (
        <div className="error-diag">Diagnostic ID: {error.diagnosticId}</div>
      ) : null}
      {onRetry ? (
        <button type="button" className="btn btn-secondary btn-sm" onClick={onRetry}>
          Retry
        </button>
      ) : null}
    </div>
  );
}

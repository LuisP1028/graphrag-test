import {
  loadStaticGraph,
  loadStaticMethodology,
  staticGetHealth,
  staticGetModelsStatus,
  staticGetNodeDetail,
  staticPostQuery,
} from "./staticRuntime";
import type {
  ErrorEnvelope,
  GraphPayload,
  HealthDTO,
  MethodologyDTO,
  ModelsStatusDTO,
  NodeDetail,
  QueryResponse,
  RefreshJobDTO,
} from "./types";

export const IS_STATIC_PAGES = import.meta.env.VITE_STATIC_PAGES === "true";

export class ApiError extends Error {
  status: number;
  code: string;
  hint: string;
  diagnosticId: string;
  details: Record<string, unknown>;

  constructor(
    status: number,
    code: string,
    message: string,
    hint: string,
    diagnosticId = "",
    details: Record<string, unknown> = {}
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.hint = hint;
    this.diagnosticId = diagnosticId;
    this.details = details;
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });

  if (!resp.ok) {
    let parsed: ErrorEnvelope | null = null;
    try {
      parsed = (await resp.json()) as ErrorEnvelope;
    } catch {
      parsed = null;
    }
    if (parsed?.error) {
      throw new ApiError(
        resp.status,
        parsed.error.code,
        parsed.error.message,
        parsed.error.hint,
        parsed.error.diagnostic_id,
        parsed.error.details ?? {}
      );
    }
    throw new ApiError(
      resp.status,
      "http_error",
      `Request failed with HTTP ${resp.status}`,
      "Retry or inspect backend logs."
    );
  }

  return (await resp.json()) as T;
}

export function getHealth(): Promise<HealthDTO> {
  if (IS_STATIC_PAGES) return staticGetHealth();
  return requestJson<HealthDTO>("/api/health");
}

export function getModelsStatus(): Promise<ModelsStatusDTO> {
  if (IS_STATIC_PAGES) return staticGetModelsStatus();
  return requestJson<ModelsStatusDTO>("/api/models/status");
}

export function getMethodology(): Promise<MethodologyDTO> {
  if (IS_STATIC_PAGES) return loadStaticMethodology();
  return requestJson<MethodologyDTO>("/api/methodology");
}

export function getGraph(): Promise<GraphPayload> {
  if (IS_STATIC_PAGES) return loadStaticGraph();
  return requestJson<GraphPayload>("/api/graph");
}

export function getNodeDetail(nodeId: string): Promise<NodeDetail> {
  if (IS_STATIC_PAGES) {
    return staticGetNodeDetail(nodeId).catch((err) => {
      throw new ApiError(404, "unknown_node", String(err), "Select a node from the graph.");
    });
  }
  return requestJson<NodeDetail>(`/api/nodes/${encodeURIComponent(nodeId)}`);
}

export function postQuery(question: string): Promise<QueryResponse> {
  if (IS_STATIC_PAGES) {
    return staticPostQuery(question).catch((err) => {
      throw new ApiError(
        502,
        "hf_api_error",
        err instanceof Error ? err.message : String(err),
        "Verify your Hugging Face API token or clear it to use built-in grounded GraphRAG."
      );
    });
  }
  return requestJson<QueryResponse>("/api/query", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export function postRefresh(): Promise<{ job_id: string }> {
  if (IS_STATIC_PAGES) {
    return Promise.reject(
      new ApiError(
        400,
        "static_pages_mode",
        "Live Wikipedia/yfinance refresh requires the local FastAPI backend (`make start`).",
        "GitHub Pages serves a pre-ingested snapshot; run `python3 scripts/export_static_snapshot.py` locally to update it."
      )
    );
  }
  return requestJson<{ job_id: string }>("/api/refresh", { method: "POST" });
}

export function getRefreshJob(jobId: string): Promise<RefreshJobDTO> {
  return requestJson<RefreshJobDTO>(`/api/refresh/${encodeURIComponent(jobId)}`);
}

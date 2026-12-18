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
  return requestJson<HealthDTO>("/api/health");
}

export function getModelsStatus(): Promise<ModelsStatusDTO> {
  return requestJson<ModelsStatusDTO>("/api/models/status");
}

export function getMethodology(): Promise<MethodologyDTO> {
  return requestJson<MethodologyDTO>("/api/methodology");
}

export function getGraph(): Promise<GraphPayload> {
  return requestJson<GraphPayload>("/api/graph");
}

export function getNodeDetail(nodeId: string): Promise<NodeDetail> {
  return requestJson<NodeDetail>(`/api/nodes/${encodeURIComponent(nodeId)}`);
}

export function postQuery(question: string): Promise<QueryResponse> {
  return requestJson<QueryResponse>("/api/query", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export function postRefresh(): Promise<{ job_id: string }> {
  return requestJson<{ job_id: string }>("/api/refresh", { method: "POST" });
}

export function getRefreshJob(jobId: string): Promise<RefreshJobDTO> {
  return requestJson<RefreshJobDTO>(`/api/refresh/${encodeURIComponent(jobId)}`);
}

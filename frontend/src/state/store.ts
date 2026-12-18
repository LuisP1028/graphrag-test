import { create } from "zustand";
import {
  ApiError,
  getGraph,
  getHealth,
  getMethodology,
  getModelsStatus,
  getNodeDetail,
  getRefreshJob,
  postQuery,
  postRefresh,
} from "../api/client";
import type {
  GraphPayload,
  HealthDTO,
  MethodologyDTO,
  ModelsStatusDTO,
  NodeDetail,
  QueryResponse,
  RefreshJobDTO,
  RoleId,
} from "../api/types";
import {
  DEFAULT_FILTERS,
  loadPersistedState,
  savePersistedState,
  type FilterState,
  type LensFilter,
} from "./persistence";

export type GraphStatus = "loading" | "empty" | "ready" | "error";
export type QueryStatus = "idle" | "loading" | "ready" | "error";

interface AppStoreState {
  health: HealthDTO | null;
  models: ModelsStatusDTO | null;
  methodology: MethodologyDTO | null;
  graph: GraphPayload | null;
  graphStatus: GraphStatus;
  graphError: ApiError | null;

  filters: FilterState;
  selectedNodeId: string | null;
  selectedDetail: NodeDetail | null;
  detailLoading: boolean;
  detailError: ApiError | null;

  question: string;
  queryValidationError: string | null;
  queryStatus: QueryStatus;
  queryStartedAt: number | null;
  queryResponse: QueryResponse | null;
  queryError: ApiError | null;
  highlightedNodeIds: string[];
  highlightedEdgeIds: string[];

  refreshJob: RefreshJobDTO | null;
  refreshError: ApiError | null;

  bootstrap: () => Promise<void>;
  pollModels: () => Promise<void>;
  setLens: (lens: LensFilter) => void;
  toggleRole: (role: RoleId) => void;
  setSearch: (search: string) => void;
  resetFilters: () => void;
  selectNode: (nodeId: string | null) => Promise<void>;
  setQuestion: (q: string) => void;
  submitQuery: (overrideQuestion?: string) => Promise<void>;
  clearHighlight: () => void;
  startRefresh: () => Promise<void>;
}

let modelPollTimer: number | null = null;
let refreshPollTimer: number | null = null;

function persist(state: AppStoreState): void {
  if (!state.graph) return;
  savePersistedState({
    graphVersion: state.graph.graph_version,
    filters: state.filters,
    selectedNodeId: state.selectedNodeId,
    lastQuestion: state.question,
  });
}

export const useAppStore = create<AppStoreState>((set, get) => ({
  health: null,
  models: null,
  methodology: null,
  graph: null,
  graphStatus: "loading",
  graphError: null,

  filters: { ...DEFAULT_FILTERS },
  selectedNodeId: null,
  selectedDetail: null,
  detailLoading: false,
  detailError: null,

  question: "",
  queryValidationError: null,
  queryStatus: "idle",
  queryStartedAt: null,
  queryResponse: null,
  queryError: null,
  highlightedNodeIds: [],
  highlightedEdgeIds: [],

  refreshJob: null,
  refreshError: null,

  bootstrap: async () => {
    set({ graphStatus: "loading", graphError: null });
    try {
      const [health, models, methodology] = await Promise.all([
        getHealth(),
        getModelsStatus(),
        getMethodology(),
      ]);
      set({ health, models, methodology });

      if (
        models.embedding.state === "idle" ||
        models.embedding.state === "loading" ||
        models.llm.state === "idle" ||
        models.llm.state === "loading"
      ) {
        if (modelPollTimer === null) {
          modelPollTimer = window.setInterval(() => {
            void get().pollModels();
          }, 2500);
        }
      }

      // Health-gated graph load: prevents 409 Console Error on empty uningested DB
      if (!health.snapshot_ready) {
        set({ graph: null, graphStatus: "empty" });
        return;
      }

      const graph = await getGraph();
      const restored = loadPersistedState(graph.graph_version);
      set({
        graph,
        graphStatus: "ready",
        filters: restored?.filters ?? { ...DEFAULT_FILTERS },
        question: restored?.lastQuestion ?? "",
      });

      if (restored?.selectedNodeId) {
        void get().selectNode(restored.selectedNodeId);
      }
    } catch (err) {
      const apiErr =
        err instanceof ApiError
          ? err
          : new ApiError(500, "bootstrap_failed", String(err), "Ensure the backend server is running.");
      set({ graphStatus: "error", graphError: apiErr });
    }
  },

  pollModels: async () => {
    try {
      const models = await getModelsStatus();
      set({ models });
      const stillWarming =
        models.embedding.state === "idle" ||
        models.embedding.state === "loading" ||
        models.llm.state === "idle" ||
        models.llm.state === "loading";
      if (!stillWarming && modelPollTimer !== null) {
        window.clearInterval(modelPollTimer);
        modelPollTimer = null;
      }
    } catch {
      // Non-fatal background telemetry poll
    }
  },

  setLens: (lens) => {
    set((s) => ({ filters: { ...s.filters, lens } }));
    persist(get());
  },

  toggleRole: (role) => {
    set((s) => {
      const exists = s.filters.roles.includes(role);
      const roles = exists
        ? s.filters.roles.filter((r) => r !== role)
        : [...s.filters.roles, role];
      return { filters: { ...s.filters, roles } };
    });
    persist(get());
  },

  setSearch: (search) => {
    set((s) => ({ filters: { ...s.filters, search } }));
    persist(get());
  },

  resetFilters: () => {
    set({ filters: { ...DEFAULT_FILTERS } });
    persist(get());
  },

  selectNode: async (nodeId) => {
    if (!nodeId) {
      set({ selectedNodeId: null, selectedDetail: null, detailError: null });
      persist(get());
      return;
    }
    set({ selectedNodeId: nodeId, detailLoading: true, detailError: null });
    persist(get());
    try {
      const detail = await getNodeDetail(nodeId);
      if (get().selectedNodeId === nodeId) {
        set({ selectedDetail: detail, detailLoading: false });
      }
    } catch (err) {
      const apiErr =
        err instanceof ApiError
          ? err
          : new ApiError(500, "detail_failed", String(err), "Retry selecting the node.");
      set({ detailError: apiErr, detailLoading: false });
    }
  },

  setQuestion: (q) => {
    set({ question: q, queryValidationError: null });
    persist(get());
  },

  submitQuery: async (overrideQuestion) => {
    const raw = overrideQuestion !== undefined ? overrideQuestion : get().question;
    const trimmed = raw.trim();
    if (!trimmed) {
      set({ queryValidationError: "Enter a question about S&P 500 AI companies or the Kalecki–Levy equation." });
      return;
    }
    if (trimmed.length > 500) {
      set({ queryValidationError: "Question must be 500 characters or fewer." });
      return;
    }

    set({
      question: raw,
      queryValidationError: null,
      queryStatus: "loading",
      queryStartedAt: Date.now(),
      queryError: null,
    });
    persist(get());

    try {
      const resp = await postQuery(trimmed);
      set({
        queryStatus: "ready",
        queryResponse: resp,
        highlightedNodeIds: resp.subgraph.node_ids,
        highlightedEdgeIds: resp.subgraph.edge_ids,
      });
      void get().pollModels();
    } catch (err) {
      const apiErr =
        err instanceof ApiError
          ? err
          : new ApiError(500, "query_failed", String(err), "Verify local Hugging Face models are ready and retry.");
      set({
        queryStatus: "error",
        queryError: apiErr,
      });
      void get().pollModels();
    }
  },

  clearHighlight: () => {
    set({ highlightedNodeIds: [], highlightedEdgeIds: [] });
  },

  startRefresh: async () => {
    set({ refreshError: null });
    try {
      const { job_id } = await postRefresh();
      const job = await getRefreshJob(job_id);
      set({ refreshJob: job });

      if (refreshPollTimer !== null) {
        window.clearInterval(refreshPollTimer);
      }
      refreshPollTimer = window.setInterval(async () => {
        try {
          const cur = await getRefreshJob(job_id);
          set({ refreshJob: cur });
          if (cur.status === "completed") {
            if (refreshPollTimer !== null) {
              window.clearInterval(refreshPollTimer);
              refreshPollTimer = null;
            }
            const graph = await getGraph();
            const health = await getHealth();
            set({ graph, graphStatus: "ready", health });
          } else if (cur.status === "failed" || cur.status === "cancelled") {
            if (refreshPollTimer !== null) {
              window.clearInterval(refreshPollTimer);
              refreshPollTimer = null;
            }
            set({
              refreshError: new ApiError(
                502,
                "refresh_failed",
                cur.error ?? "Live data refresh failed.",
                "Check Wikipedia / yfinance connectivity and retry."
              ),
            });
          }
        } catch (err) {
          if (refreshPollTimer !== null) {
            window.clearInterval(refreshPollTimer);
            refreshPollTimer = null;
          }
          set({
            refreshError:
              err instanceof ApiError
                ? err
                : new ApiError(500, "refresh_poll_failed", String(err), "Retry refresh."),
          });
        }
      }, 1000);
    } catch (err) {
      const apiErr =
        err instanceof ApiError
          ? err
          : new ApiError(500, "refresh_start_failed", String(err), "Retry live ingestion.");
      set({ refreshError: apiErr });
    }
  },
}));

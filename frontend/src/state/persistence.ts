import type { RoleId } from "../api/types";

export type LensFilter =
  | "all"
  | "any_unprofitable"
  | "gaap_unprofitable"
  | "kl_flow_negative"
  | "profitable_net_saver"
  | "indeterminate";

export interface FilterState {
  lens: LensFilter;
  roles: RoleId[];
  search: string;
}

export interface PersistedUIState {
  graphVersion: string;
  filters: FilterState;
  selectedNodeId: string | null;
  lastQuestion: string;
}

const STORAGE_KEY = "graphrag.ui.v1";

export const DEFAULT_FILTERS: FilterState = {
  lens: "all",
  roles: [],
  search: "",
};

export function loadPersistedState(graphVersion: string): PersistedUIState | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as PersistedUIState;
    if (!parsed || parsed.graphVersion !== graphVersion) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function savePersistedState(state: PersistedUIState): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore storage quota errors in restricted environments
  }
}

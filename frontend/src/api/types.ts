export type RoleId =
  | "ai_semiconductors"
  | "hyperscalers_cloud"
  | "ai_servers_networking"
  | "enterprise_ai_software"
  | "ai_security_data";

export type RegimeId =
  | "gaap_unprofitable"
  | "kl_flow_negative"
  | "profitable_net_saver"
  | "indeterminate";

export type NodeType =
  | "Company"
  | "AIRole"
  | "Sector"
  | "ProfitabilityRegime"
  | "KaleckiLevyTerm";

export type EdgeType =
  | "CLASSIFIED_AS"
  | "OPERATES_IN_SECTOR"
  | "HAS_AI_ROLE"
  | "DRIVES_KL_TERM"
  | "SUPPLIES_OR_DEPENDS_ON"
  | "AI_ECOSYSTEM_LINK";

export interface FieldProvenance {
  source_tier: "yf_ttm" | "yf_sum_4q" | "row_absent_zero" | "missing";
  detail: string;
}

export interface FinancialFields {
  revenue: number | null;
  net_income: number | null;
  operating_income: number | null;
  operating_cash_flow: number | null;
  capital_expenditure: number | null;
  depreciation_amortization: number | null;
  rd_expense: number | null;
  dividends_paid: number | null;
  share_repurchases: number | null;
  fcf_reported: number | null;
  currency: string;
  fiscal_period_end: string | null;
  data_source: string;
  provenance: Record<string, FieldProvenance>;
}

export interface KLComponents {
  revenue: number | null;
  net_income: number | null;
  operating_income: number | null;
  operating_margin: number | null;
  operating_cash_flow: number | null;
  capex: number | null;
  depreciation_amortization: number | null;
  net_investment: number | null;
  rd_expense: number | null;
  dividends_paid: number | null;
  share_repurchases: number | null;
  distributions: number | null;
  distributions_lower_bound: number | null;
  fcf_computed: number | null;
  fcf_reported: number | null;
  fcf_discrepancy_pct: number | null;
  kl_net_balance: number | null;
}

export interface Classification {
  gaap_unprofitable: boolean | null;
  kl_flow_negative: boolean | null;
  kl_cash_burner: boolean | null;
  kl_distribution_dissaver: boolean | null;
  profitable_net_saver: boolean | null;
  primary_regime: RegimeId;
  regimes: RegimeId[];
  indeterminate_reasons: string[];
}

export interface CompanySnapshot {
  ticker: string;
  name: string;
  cik: string | null;
  gics_sector: string;
  gics_sub_industry: string;
  primary_role: RoleId;
  secondary_roles: RoleId[];
  ai_rationale: string;
  fetched_at: string;
  is_stale: boolean;
  fields: FinancialFields;
  kl: KLComponents;
  classification: Classification;
}

export interface GraphNodeDTO {
  id: string;
  node_type: NodeType;
  label: string;
  ticker: string | null;
  primary_role: RoleId | null;
  gics_sector: string | null;
  primary_regime: RegimeId | null;
  regimes: RegimeId[];
  gaap_unprofitable: boolean | null;
  kl_flow_negative: boolean | null;
  kl_cash_burner: boolean | null;
  kl_distribution_dissaver: boolean | null;
  profitable_net_saver: boolean | null;
  net_income: number | null;
  operating_income: number | null;
  capex: number | null;
  fcf_computed: number | null;
  distributions: number | null;
  kl_net_balance: number | null;
  fiscal_period_end: string | null;
  data_source: string | null;
  is_stale: boolean;
  description: string;
}

export interface GraphEdgeDTO {
  id: string;
  source: string;
  target: string;
  edge_type: EdgeType;
  weight: number | null;
  label: string;
  rationale: string | null;
  source_url: string | null;
  relation: string | null;
  mapping: string | null;
}

export interface CohortCounts {
  total_companies: number;
  gaap_unprofitable: number;
  kl_flow_negative: number;
  kl_cash_burner: number;
  kl_distribution_dissaver: number;
  dual_unprofitable: number;
  profitable_net_saver: number;
  indeterminate: number;
}

export interface RoleDefinitionDTO {
  id: RoleId;
  label: string;
  description: string;
}

export interface GraphPayload {
  run_id: string;
  graph_version: string;
  fetched_at: string;
  sp500_count: number;
  counts: CohortCounts;
  roles: RoleDefinitionDTO[];
  nodes: GraphNodeDTO[];
  edges: GraphEdgeDTO[];
}

export interface NeighborLinkDTO {
  edge_id: string;
  edge_type: EdgeType;
  direction: "outgoing" | "incoming";
  node_id: string;
  node_label: string;
  node_type: NodeType;
  weight: number | null;
  rationale: string | null;
  source_url: string | null;
}

export interface NodeDetail {
  node: GraphNodeDTO;
  snapshot: CompanySnapshot | null;
  neighbors: NeighborLinkDTO[];
  verbalization: string;
}

export interface MethodologyDTO {
  identity_latex: string;
  identity_text: string;
  identity_note: string;
  terms: Array<Record<string, string>>;
  firm_mapping: Array<Record<string, string>>;
  lenses: Array<Record<string, string>>;
  missing_data_policy: Array<Record<string, string>>;
  ai_classification_rules: string[];
}

export interface CitationDTO {
  cite_id: string;
  kind: "company" | "analytic" | "edge" | "regime" | "methodology";
  node_id: string | null;
  ticker: string | null;
  label: string;
  metrics_summary: string;
  fiscal_period_end: string | null;
  data_source: string | null;
}

export interface GroundingDTO {
  status: "ok" | "warning";
  cited_ids: string[];
  unknown_cite_ids: string[];
  fabricated_tickers: string[];
  ungrounded_numbers: string[];
  misattributed_claims: string[];
  repair_attempted: boolean;
  notes: string[];
}

export interface SubgraphDTO {
  node_ids: string[];
  edge_ids: string[];
  explicit_anchors: string[];
  semantic_anchors: string[];
  insufficient_context: boolean;
  insufficient_reason: string | null;
}

export interface QueryTimingsDTO {
  entity_match_ms: number;
  embed_ms: number;
  traversal_ms: number;
  prompt_ms: number;
  llm_ms: number;
  grounding_ms: number;
  total_ms: number;
}

export interface QueryResponse {
  question: string;
  answer: string;
  model_id: string;
  embed_model_id: string;
  device: string;
  llm_invoked: boolean;
  citations: CitationDTO[];
  grounding: GroundingDTO;
  subgraph: SubgraphDTO;
  timings: QueryTimingsDTO;
  graph_version: string;
}

export interface RefreshJobDTO {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  started_at: string;
  finished_at: string | null;
  progress_completed: number;
  progress_total: number;
  current_ticker: string | null;
  run_id: string | null;
  error: string | null;
}

export interface ModelInfoDTO {
  role: "embedding" | "llm";
  model_id: string;
  device: string;
  state: "idle" | "loading" | "ready" | "failed";
  load_ms: number | null;
  error: string | null;
}

export interface MemoryTelemetryDTO {
  rss_mb: number;
  phys_footprint_mb: number;
  mps_allocated_mb: number | null;
  mps_driver_mb: number | null;
  budget_mb: number;
  mps_driver_budget_mb: number;
  within_budget: boolean;
}

export interface ModelsStatusDTO {
  embedding: ModelInfoDTO;
  llm: ModelInfoDTO;
  memory: MemoryTelemetryDTO;
  last_query_latency_ms: number | null;
}

export interface HealthDTO {
  status: "ok" | "degraded";
  snapshot_ready: boolean;
  run_id: string | null;
  graph_version: string | null;
  models: ModelsStatusDTO;
}

export interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
    hint: string;
    details: Record<string, unknown>;
    diagnostic_id: string;
  };
}

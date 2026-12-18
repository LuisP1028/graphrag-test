"""Pydantic v2 domain models and strict REST DTOs."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RoleId = Literal[
    "ai_semiconductors",
    "hyperscalers_cloud",
    "ai_servers_networking",
    "enterprise_ai_software",
    "ai_security_data",
]

RegimeId = Literal[
    "gaap_unprofitable",
    "kl_flow_negative",
    "profitable_net_saver",
    "indeterminate",
]

NodeType = Literal[
    "Company",
    "AIRole",
    "Sector",
    "ProfitabilityRegime",
    "KaleckiLevyTerm",
]

EdgeType = Literal[
    "CLASSIFIED_AS",
    "OPERATES_IN_SECTOR",
    "HAS_AI_ROLE",
    "DRIVES_KL_TERM",
    "SUPPLIES_OR_DEPENDS_ON",
    "AI_ECOSYSTEM_LINK",
]


class StrictDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FieldProvenance(StrictDTO):
    source_tier: Literal["yf_ttm", "yf_sum_4q", "row_absent_zero", "missing"]
    detail: str


class FinancialFields(StrictDTO):
    revenue: float | None = None
    net_income: float | None = None
    operating_income: float | None = None
    operating_cash_flow: float | None = None
    capital_expenditure: float | None = None
    depreciation_amortization: float | None = None
    rd_expense: float | None = None
    dividends_paid: float | None = None
    share_repurchases: float | None = None
    fcf_reported: float | None = None
    currency: str = "USD"
    fiscal_period_end: str | None = None
    data_source: str = "yfinance"
    provenance: dict[str, FieldProvenance] = Field(default_factory=dict)


class KLComponents(StrictDTO):
    revenue: float | None = None
    net_income: float | None = None
    operating_income: float | None = None
    operating_margin: float | None = None
    operating_cash_flow: float | None = None
    capex: float | None = None
    depreciation_amortization: float | None = None
    net_investment: float | None = None
    rd_expense: float | None = None
    dividends_paid: float | None = None
    share_repurchases: float | None = None
    distributions: float | None = None
    distributions_lower_bound: float | None = None
    fcf_computed: float | None = None
    fcf_reported: float | None = None
    fcf_discrepancy_pct: float | None = None
    kl_net_balance: float | None = None


class Classification(StrictDTO):
    gaap_unprofitable: bool | None = None
    kl_flow_negative: bool | None = None
    kl_cash_burner: bool | None = None
    kl_distribution_dissaver: bool | None = None
    profitable_net_saver: bool | None = None
    primary_regime: RegimeId
    regimes: list[RegimeId]
    indeterminate_reasons: list[str] = Field(default_factory=list)


class CompanySnapshot(StrictDTO):
    ticker: str
    name: str
    cik: str | None = None
    gics_sector: str
    gics_sub_industry: str
    primary_role: RoleId
    secondary_roles: list[RoleId] = Field(default_factory=list)
    ai_rationale: str
    fetched_at: str
    is_stale: bool = False
    fields: FinancialFields
    kl: KLComponents
    classification: Classification


class SP500Constituent(StrictDTO):
    ticker: str
    name: str
    gics_sector: str
    gics_sub_industry: str
    cik: str | None = None


class ExclusionRecord(StrictDTO):
    ticker: str
    name: str
    reason: str


class IngestionFailure(StrictDTO):
    ticker: str
    error: str
    carried_forward: bool = False


class ActiveSnapshot(StrictDTO):
    run_id: str
    created_at: str
    sp500_count: int
    companies: list[CompanySnapshot]
    constituents: list[SP500Constituent] = Field(default_factory=list)
    exclusions: list[ExclusionRecord] = Field(default_factory=list)
    failures: list[IngestionFailure] = Field(default_factory=list)


class IngestionResult(StrictDTO):
    run_id: str
    created_at: str
    sp500_count: int
    resolved_count: int
    fetched_count: int
    stale_count: int
    failed_count: int
    failures: list[IngestionFailure] = Field(default_factory=list)
    exclusions: list[ExclusionRecord] = Field(default_factory=list)


class GraphNodeDTO(StrictDTO):
    id: str
    node_type: NodeType
    label: str
    ticker: str | None = None
    primary_role: RoleId | None = None
    gics_sector: str | None = None
    primary_regime: RegimeId | None = None
    regimes: list[RegimeId] = Field(default_factory=list)
    gaap_unprofitable: bool | None = None
    kl_flow_negative: bool | None = None
    kl_cash_burner: bool | None = None
    kl_distribution_dissaver: bool | None = None
    profitable_net_saver: bool | None = None
    net_income: float | None = None
    operating_income: float | None = None
    capex: float | None = None
    fcf_computed: float | None = None
    distributions: float | None = None
    kl_net_balance: float | None = None
    fiscal_period_end: str | None = None
    data_source: str | None = None
    is_stale: bool = False
    description: str = ""


class GraphEdgeDTO(StrictDTO):
    id: str
    source: str
    target: str
    edge_type: EdgeType
    weight: float | None = None
    label: str = ""
    rationale: str | None = None
    source_url: str | None = None
    relation: str | None = None
    mapping: str | None = None


class CohortCounts(StrictDTO):
    total_companies: int
    gaap_unprofitable: int
    kl_flow_negative: int
    kl_cash_burner: int
    kl_distribution_dissaver: int
    dual_unprofitable: int
    profitable_net_saver: int
    indeterminate: int


class RoleDefinitionDTO(StrictDTO):
    id: RoleId
    label: str
    description: str


class GraphPayload(StrictDTO):
    run_id: str
    graph_version: str
    fetched_at: str
    sp500_count: int
    counts: CohortCounts
    roles: list[RoleDefinitionDTO]
    nodes: list[GraphNodeDTO]
    edges: list[GraphEdgeDTO]


class NeighborLinkDTO(StrictDTO):
    edge_id: str
    edge_type: EdgeType
    direction: Literal["outgoing", "incoming"]
    node_id: str
    node_label: str
    node_type: NodeType
    weight: float | None = None
    rationale: str | None = None
    source_url: str | None = None


class NodeDetail(StrictDTO):
    node: GraphNodeDTO
    snapshot: CompanySnapshot | None = None
    neighbors: list[NeighborLinkDTO]
    verbalization: str


class MethodologyDTO(StrictDTO):
    identity_latex: str
    identity_text: str
    identity_note: str
    terms: list[dict[str, str]]
    firm_mapping: list[dict[str, str]]
    lenses: list[dict[str, str]]
    missing_data_policy: list[dict[str, str]]
    ai_classification_rules: list[str]


class QueryRequest(StrictDTO):
    question: str

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question must contain at least 1 non-whitespace character.")
        if len(cleaned) > 500:
            raise ValueError("Question must be 500 characters or fewer.")
        return cleaned


class CitationDTO(StrictDTO):
    cite_id: str
    kind: Literal["company", "analytic", "edge", "regime", "methodology"]
    node_id: str | None = None
    ticker: str | None = None
    label: str
    metrics_summary: str
    fiscal_period_end: str | None = None
    data_source: str | None = None


class GroundingDTO(StrictDTO):
    status: Literal["ok", "warning"]
    cited_ids: list[str]
    unknown_cite_ids: list[str]
    fabricated_tickers: list[str]
    ungrounded_numbers: list[str]
    misattributed_claims: list[str]
    repair_attempted: bool = False
    notes: list[str] = Field(default_factory=list)


class SubgraphDTO(StrictDTO):
    node_ids: list[str]
    edge_ids: list[str]
    explicit_anchors: list[str]
    semantic_anchors: list[str]
    insufficient_context: bool = False
    insufficient_reason: str | None = None


class QueryTimingsDTO(StrictDTO):
    entity_match_ms: float
    embed_ms: float
    traversal_ms: float
    prompt_ms: float
    llm_ms: float
    grounding_ms: float
    total_ms: float


class QueryResponse(StrictDTO):
    question: str
    answer: str
    model_id: str
    embed_model_id: str
    device: str
    llm_invoked: bool
    citations: list[CitationDTO]
    grounding: GroundingDTO
    subgraph: SubgraphDTO
    timings: QueryTimingsDTO
    graph_version: str


class RefreshJobDTO(StrictDTO):
    job_id: str
    status: Literal["queued", "running", "completed", "failed", "cancelled"]
    started_at: str
    finished_at: str | None = None
    progress_completed: int
    progress_total: int
    current_ticker: str | None = None
    run_id: str | None = None
    error: str | None = None


class ModelInfoDTO(StrictDTO):
    role: Literal["embedding", "llm"]
    model_id: str
    device: str
    state: Literal["idle", "loading", "ready", "failed"]
    load_ms: float | None = None
    error: str | None = None


class MemoryTelemetryDTO(StrictDTO):
    rss_mb: float
    phys_footprint_mb: float
    mps_allocated_mb: float | None = None
    mps_driver_mb: float | None = None
    budget_mb: int
    mps_driver_budget_mb: int
    within_budget: bool


class ModelsStatusDTO(StrictDTO):
    embedding: ModelInfoDTO
    llm: ModelInfoDTO
    memory: MemoryTelemetryDTO
    last_query_latency_ms: float | None = None


class HealthDTO(StrictDTO):
    status: Literal["ok", "degraded"]
    snapshot_ready: bool
    run_id: str | None = None
    graph_version: str | None = None
    models: ModelsStatusDTO

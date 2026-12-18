import { formatPct, formatUsd } from "../lib/format";
import type {
  CitationDTO,
  GraphEdgeDTO,
  GraphNodeDTO,
  GraphPayload,
  HealthDTO,
  MethodologyDTO,
  ModelsStatusDTO,
  NodeDetail,
  QueryResponse,
} from "./types";

const HF_TOKEN_STORAGE_KEY = "graphrag_kl_hf_token";
const HF_MODEL_STORAGE_KEY = "graphrag_kl_hf_model";
const HF_ROUTER_URL = "https://router.huggingface.co/v1/chat/completions";

export const DEFAULT_HF_ROUTER_MODEL = "Qwen/Qwen3-30B-A3B";
export const HF_ROUTER_MODEL_OPTIONS: string[] = [
  "Qwen/Qwen3-30B-A3B",
  "meta-llama/Llama-3.3-70B-Instruct",
  "meta-llama/Llama-3.1-8B-Instruct",
  "Qwen/Qwen3-14B",
  "Qwen/Qwen3.5-9B",
];

let cachedGraph: GraphPayload | null = null;
let cachedMethodology: MethodologyDTO | null = null;
let cachedNodes: Record<string, NodeDetail> | null = null;
let lastStaticLatencyMs: number | null = null;

function staticUrl(file: string): string {
  const base = import.meta.env.BASE_URL || "./";
  const prefix = base.endsWith("/") ? base : `${base}/`;
  return `${prefix}static-data/${file}`;
}

export function getSavedHfToken(): string {
  try {
    return window.localStorage.getItem(HF_TOKEN_STORAGE_KEY) ?? "";
  } catch {
    return "";
  }
}

export function saveHfToken(token: string): void {
  try {
    const clean = token.trim();
    if (clean) {
      window.localStorage.setItem(HF_TOKEN_STORAGE_KEY, clean);
    } else {
      window.localStorage.removeItem(HF_TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage quota / private-browsing errors
  }
}

export function getSavedHfModel(): string {
  try {
    const saved = window.localStorage.getItem(HF_MODEL_STORAGE_KEY) ?? "";
    return saved.trim() || DEFAULT_HF_ROUTER_MODEL;
  } catch {
    return DEFAULT_HF_ROUTER_MODEL;
  }
}

export function saveHfModel(modelId: string): void {
  try {
    const clean = modelId.trim() || DEFAULT_HF_ROUTER_MODEL;
    window.localStorage.setItem(HF_MODEL_STORAGE_KEY, clean);
  } catch {
    // Ignore storage errors
  }
}

async function fetchStaticJson<T>(file: string): Promise<T> {
  const resp = await fetch(staticUrl(file));
  if (!resp.ok) {
    throw new Error(`Failed loading static snapshot '${file}' (HTTP ${resp.status}).`);
  }
  return (await resp.json()) as T;
}

export async function loadStaticGraph(): Promise<GraphPayload> {
  if (!cachedGraph) {
    cachedGraph = await fetchStaticJson<GraphPayload>("graph.json");
  }
  return cachedGraph;
}

export async function loadStaticMethodology(): Promise<MethodologyDTO> {
  if (!cachedMethodology) {
    cachedMethodology = await fetchStaticJson<MethodologyDTO>("methodology.json");
  }
  return cachedMethodology;
}

async function loadStaticNodes(): Promise<Record<string, NodeDetail>> {
  if (!cachedNodes) {
    cachedNodes = await fetchStaticJson<Record<string, NodeDetail>>("nodes.json");
  }
  return cachedNodes;
}

export async function staticGetNodeDetail(nodeId: string): Promise<NodeDetail> {
  const nodes = await loadStaticNodes();
  const detail = nodes[nodeId];
  if (!detail) {
    throw new Error(`Unknown node '${nodeId}' in static snapshot.`);
  }
  return detail;
}

export async function staticGetModelsStatus(): Promise<ModelsStatusDTO> {
  const hasToken = getSavedHfToken().length > 0;
  const activeModel = hasToken ? getSavedHfModel() : "GraphRAG-Deterministic (Add HF Token for LLM)";
  return {
    embedding: {
      role: "embedding",
      model_id: "static-graph-index",
      device: "browser",
      state: "ready",
      load_ms: 0,
      error: null,
    },
    llm: {
      role: "llm",
      model_id: activeModel,
      device: hasToken ? "hf-api" : "browser",
      state: "ready",
      load_ms: 0,
      error: null,
    },
    memory: {
      rss_mb: 0,
      phys_footprint_mb: 0,
      mps_allocated_mb: null,
      mps_driver_mb: null,
      budget_mb: 2560,
      mps_driver_budget_mb: 1792,
      within_budget: true,
    },
    last_query_latency_ms: lastStaticLatencyMs,
  };
}

export async function staticGetHealth(): Promise<HealthDTO> {
  const [graph, models] = await Promise.all([loadStaticGraph(), staticGetModelsStatus()]);
  return {
    status: "ok",
    snapshot_ready: true,
    run_id: graph.run_id,
    graph_version: graph.graph_version,
    models,
  };
}

function summarizeCompanyMetrics(node: GraphNodeDTO, detail: NodeDetail | undefined): string {
  const kl = detail?.snapshot?.kl;
  const ni = formatUsd(kl?.net_income ?? node.net_income);
  const oi = formatUsd(kl?.operating_income ?? node.operating_income);
  const ocf = formatUsd(kl?.operating_cash_flow);
  const capex = formatUsd(kl?.capex ?? node.capex);
  const fcf = formatUsd(kl?.fcf_computed ?? node.fcf_computed);
  const dist = formatUsd(kl?.distributions ?? node.distributions);
  const klNet = formatUsd(kl?.kl_net_balance ?? node.kl_net_balance);
  const margin = kl?.operating_margin !== null && kl?.operating_margin !== undefined
    ? ` | OpMargin ${formatPct(kl.operating_margin)}`
    : "";
  const flags: string[] = [];
  if (node.gaap_unprofitable) flags.push("GAAP Unprofitable");
  if (node.kl_cash_burner) flags.push("KL CapEx Cash Burner (FCF < 0)");
  if (node.kl_distribution_dissaver) flags.push("KL Distribution Dissaver (KL Net < 0, FCF >= 0)");
  if (node.profitable_net_saver) flags.push("Profitable Net Saver");
  if (node.primary_regime === "indeterminate") flags.push("Indeterminate");
  return `Regime: ${flags.join(", ") || node.primary_regime || "unknown"} | GAAP NI ${ni} | OpInc ${oi}${margin} | OCF ${ocf} | CapEx ${capex} | FCF ${fcf} | Dist ${dist} | KL Net Balance ${klNet}`;
}

function companyCiteId(ticker: string): string {
  return `T:${ticker}`;
}

function edgeCiteId(edge: GraphEdgeDTO): string {
  const src = edge.source.replace(/^company:/, "");
  const dst = edge.target.replace(/^company:/, "");
  return `E:${src}->${dst}`;
}

interface RetrievedContext {
  explicitCompanyNodes: GraphNodeDTO[];
  cohortCompanyNodes: GraphNodeDTO[];
  supplyEdges: GraphEdgeDTO[];
  subgraphNodeIds: string[];
  subgraphEdgeIds: string[];
  citations: CitationDTO[];
  factBlock: string;
  intent: {
    asksUnprofitable: boolean;
    asksCashBurnerVsDissaver: boolean;
    asksSupplyChain: boolean;
    asksCompare: boolean;
  };
}

function retrieveStaticSubgraph(
  question: string,
  graph: GraphPayload,
  nodesMap: Record<string, NodeDetail>
): RetrievedContext {
  const qLower = question.toLowerCase();
  const companies = graph.nodes.filter((n) => n.node_type === "Company" && n.ticker);
  const byId = new Map<string, GraphNodeDTO>(graph.nodes.map((n) => [n.id, n]));

  // 1. Explicit ticker & company-name matching
  const explicitCompanyNodes: GraphNodeDTO[] = [];
  const seenCompanyIds = new Set<string>();
  const upperTokens = new Set(question.toUpperCase().match(/\b[A-Z]{1,5}\b/g) ?? []);

  for (const c of companies) {
    const ticker = (c.ticker ?? "").toUpperCase();
    const detail = nodesMap[c.id];
    const fullName = (detail?.snapshot?.name ?? c.label).toLowerCase();
    const shortName = fullName
      .replace(/\b(inc\.?|corp\.?|corporation|co\.?|company|holdings|platforms|technologies|systems|group|ltd\.?)\b/g, "")
      .trim();

    const tickerHit = ticker.length >= 2 && upperTokens.has(ticker);
    const nameHit =
      (shortName.length >= 4 && qLower.includes(shortName)) ||
      (fullName.length >= 4 && qLower.includes(fullName));

    if ((tickerHit || nameHit) && !seenCompanyIds.has(c.id)) {
      seenCompanyIds.add(c.id);
      explicitCompanyNodes.push(c);
    }
  }

  // 2. Intent signals
  const asksCashBurnerVsDissaver =
    /dissaver|cash\s*burner|distinguish|distribution/i.test(question);
  const asksSupplyChain =
    /suppl|upstream|downstream|ecosystem|connect|depend|chip|gpu|server|foundry|cloud/i.test(question);
  const asksUnprofitable =
    /unprofit|loss|gaap|kalecki|levy|flow[\s-]*negative|negative|burn|dissav/i.test(question);
  const asksCompare = /compar|versus|\bvs\.?\b|between|difference/i.test(question);

  // 3. Cohort selection
  const gaapUnprof = companies.filter((c) => c.gaap_unprofitable === true);
  const klCashBurners = companies.filter((c) => c.kl_cash_burner === true);
  const klDissavers = companies.filter((c) => c.kl_distribution_dissaver === true);
  const klFlowNeg = companies.filter((c) => c.kl_flow_negative === true);

  const cohortCompanyNodes: GraphNodeDTO[] = [];
  const addCohort = (list: GraphNodeDTO[]) => {
    for (const c of list) {
      if (!seenCompanyIds.has(c.id)) {
        seenCompanyIds.add(c.id);
        cohortCompanyNodes.push(c);
      }
    }
  };

  if (asksCashBurnerVsDissaver) {
    addCohort(klCashBurners);
    addCohort(klDissavers);
  } else if (asksUnprofitable && explicitCompanyNodes.length === 0) {
    addCohort(gaapUnprof);
    addCohort(klFlowNeg);
  }

  // Match AI roles mentioned in question
  for (const role of graph.roles) {
    const roleWords = role.label.toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length >= 4);
    if (roleWords.some((w) => qLower.includes(w))) {
      addCohort(companies.filter((c) => c.primary_role === role.id).slice(0, 8));
    }
  }

  // Fallback keyword search across company descriptions/labels if still empty
  if (explicitCompanyNodes.length === 0 && cohortCompanyNodes.length === 0) {
    const keywords = qLower
      .split(/[^a-z0-9]+/)
      .filter((w) => w.length >= 4 && !["which", "what", "about", "companies", "graph", "show", "tell", "from", "with", "that", "their"].includes(w));
    const scored = companies
      .map((c) => {
        const hay = `${c.label} ${c.ticker ?? ""} ${c.gics_sector ?? ""} ${c.description} ${nodesMap[c.id]?.verbalization ?? ""}`.toLowerCase();
        const score = keywords.reduce((acc, k) => acc + (hay.includes(k) ? 1 : 0), 0);
        return { c, score };
      })
      .filter((x) => x.score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, 8)
      .map((x) => x.c);
    addCohort(scored.length > 0 ? scored : [...gaapUnprof, ...klCashBurners, ...klDissavers.slice(0, 4)]);
  }

  const activeCompanyIds = new Set<string>([
    ...explicitCompanyNodes.map((c) => c.id),
    ...cohortCompanyNodes.map((c) => c.id),
  ]);

  // 4. Supply-chain & ecosystem edges
  const supplyEdges: GraphEdgeDTO[] = [];
  const subNodeIds = new Set<string>(activeCompanyIds);
  const subEdgeIds = new Set<string>();

  for (const edge of graph.edges) {
    const isSupply =
      edge.edge_type === "SUPPLIES_OR_DEPENDS_ON" || edge.edge_type === "AI_ECOSYSTEM_LINK";
    const touchesExplicit =
      explicitCompanyNodes.some((c) => c.id === edge.source || c.id === edge.target);
    const touchesBothActive = activeCompanyIds.has(edge.source) && activeCompanyIds.has(edge.target);

    if (isSupply && (touchesBothActive || (asksSupplyChain && touchesExplicit))) {
      supplyEdges.push(edge);
      subEdgeIds.add(edge.id);
      subNodeIds.add(edge.source);
      subNodeIds.add(edge.target);
    } else if (
      (edge.edge_type === "CLASSIFIED_AS" || edge.edge_type === "DRIVES_KL_TERM") &&
      activeCompanyIds.has(edge.source)
    ) {
      subEdgeIds.add(edge.id);
      subNodeIds.add(edge.target);
    }
  }

  // Ensure endpoints of included supply edges are also in citation list
  const citedCompanies: GraphNodeDTO[] = [...explicitCompanyNodes, ...cohortCompanyNodes];
  for (const nid of subNodeIds) {
    const node = byId.get(nid);
    if (node?.node_type === "Company" && !citedCompanies.some((c) => c.id === node.id)) {
      citedCompanies.push(node);
    }
  }

  // 5. Build canonical citations & compact verified fact sheet
  const citations: CitationDTO[] = [];
  const factLines: string[] = [];

  factLines.push(
    `S&P 500 AI Universe Totals (${graph.counts.total_companies} AI companies out of ${graph.sp500_count} S&P 500 constituents, snapshot ${graph.fetched_at}):`,
    `- GAAP Unprofitable (Net Income < 0 or Operating Income < 0): ${graph.counts.gaap_unprofitable} (${gaapUnprof.map((c) => `[${companyCiteId(c.ticker!)}]`).join(", ") || "none"})`,
    `- Kalecki-Levy CapEx-Flow Negative total: ${graph.counts.kl_flow_negative} = ${graph.counts.kl_cash_burner} CapEx Cash Burners (FCF < 0: ${klCashBurners.map((c) => `[${companyCiteId(c.ticker!)}]`).join(", ") || "none"}) + ${graph.counts.kl_distribution_dissaver} Distribution Dissavers (FCF >= 0 but KL Net Balance = FCF - Distributions < 0: ${klDissavers.map((c) => `[${companyCiteId(c.ticker!)}]`).join(", ") || "none"})`,
    `- Profitable Net Savers: ${graph.counts.profitable_net_saver} | Indeterminate: ${graph.counts.indeterminate}`,
    ""
  );

  for (const c of citedCompanies.slice(0, 18)) {
    const detail = nodesMap[c.id];
    const cid = companyCiteId(c.ticker!);
    const summary = summarizeCompanyMetrics(c, detail);
    citations.push({
      cite_id: cid,
      kind: "company",
      node_id: c.id,
      ticker: c.ticker,
      label: `${c.ticker} (${detail?.snapshot?.name ?? c.label})`,
      metrics_summary: summary,
      fiscal_period_end: c.fiscal_period_end,
      data_source: c.data_source,
    });
    factLines.push(`[${cid}] ${detail?.snapshot?.name ?? c.label} (${c.primary_role ?? "ai"}): ${summary}`);
  }

  if (supplyEdges.length > 0) {
    factLines.push("", "Verified Supply-Chain & Ecosystem Edges (direction: supplier/source -> customer/target):");
    for (const e of supplyEdges.slice(0, 14)) {
      const eid = edgeCiteId(e);
      const srcLabel = byId.get(e.source)?.ticker ?? e.source;
      const dstLabel = byId.get(e.target)?.ticker ?? e.target;
      const rationale = e.rationale ?? e.label;
      citations.push({
        cite_id: eid,
        kind: "edge",
        node_id: e.source,
        ticker: srcLabel,
        label: `${srcLabel} -> ${dstLabel} (${e.edge_type})`,
        metrics_summary: rationale,
        fiscal_period_end: null,
        data_source: e.source_url ?? "curated-ecosystem",
      });
      factLines.push(`[${eid}] ${srcLabel} -> ${dstLabel} (${e.relation ?? e.edge_type}): ${rationale}`);
    }
  }

  return {
    explicitCompanyNodes,
    cohortCompanyNodes,
    supplyEdges,
    subgraphNodeIds: Array.from(subNodeIds),
    subgraphEdgeIds: Array.from(subEdgeIds),
    citations,
    factBlock: factLines.join("\n"),
    intent: {
      asksUnprofitable,
      asksCashBurnerVsDissaver,
      asksSupplyChain,
      asksCompare,
    },
  };
}

function buildDeterministicGroundedAnswer(
  graph: GraphPayload,
  nodesMap: Record<string, NodeDetail>,
  ctx: RetrievedContext
): string {
  const companies = graph.nodes.filter((n) => n.node_type === "Company" && n.ticker);
  const gaapUnprof = companies.filter((c) => c.gaap_unprofitable === true);
  const klCashBurners = companies.filter((c) => c.kl_cash_burner === true);
  const klDissavers = companies.filter((c) => c.kl_distribution_dissaver === true);

  const fmtCompany = (c: GraphNodeDTO) => {
    const kl = nodesMap[c.id]?.snapshot?.kl;
    return `[${companyCiteId(c.ticker!)}] (${nodesMap[c.id]?.snapshot?.name ?? c.label}: GAAP NI ${formatUsd(kl?.net_income ?? c.net_income)}, OpInc ${formatUsd(kl?.operating_income ?? c.operating_income)}, OCF ${formatUsd(kl?.operating_cash_flow)}, CapEx ${formatUsd(kl?.capex ?? c.capex)}, FCF ${formatUsd(kl?.fcf_computed ?? c.fcf_computed)}, Distributions ${formatUsd(kl?.distributions ?? c.distributions)}, KL Net Balance ${formatUsd(kl?.kl_net_balance ?? c.kl_net_balance)})`;
  };

  const parts: string[] = [];

  if (ctx.intent.asksSupplyChain && ctx.supplyEdges.length > 0) {
    parts.push(
      `In the S&P 500 AI knowledge graph, hyperscaler/cloud CapEx flows connect directly to upstream semiconductor and server suppliers through ${ctx.supplyEdges.length} verified supply-chain link(s):`
    );
    for (const e of ctx.supplyEdges.slice(0, 8)) {
      const srcTicker = e.source.replace(/^company:/, "");
      const dstTicker = e.target.replace(/^company:/, "");
      parts.push(`• [${edgeCiteId(e)}] [${companyCiteId(srcTicker)}] → [${companyCiteId(dstTicker)}]: ${e.rationale ?? e.label}.`);
    }
    if (ctx.explicitCompanyNodes.length > 0) {
      parts.push(
        "",
        "Key CapEx & Kalecki–Levy cash-flow profiles for the queried firms:",
        ...ctx.explicitCompanyNodes.map((c) => `• ${fmtCompany(c)}`)
      );
    }
    return parts.join("\n");
  }

  if (ctx.intent.asksCashBurnerVsDissaver) {
    parts.push(
      `Under the Kalecki–Levy profit identity (KL Net Balance = OCF − CapEx − Distributions = FCF − Distributions), the ${graph.counts.kl_flow_negative} flow-negative S&P 500 AI firms split into two distinct mechanisms:`
    );
    parts.push(
      `1. CapEx Cash Burners (${graph.counts.kl_cash_burner} firms — FCF < 0 before shareholder payouts, meaning capital expenditures alone exceed operating cash flow): ${klCashBurners.map(fmtCompany).join("; ")}.`
    );
    parts.push(
      `2. Distribution Dissavers (${graph.counts.kl_distribution_dissaver} firms — FCF >= 0, but Dividends + Buybacks exceed FCF so KL Net Balance < 0): ${klDissavers.map(fmtCompany).join("; ")}.`
    );
    return parts.join("\n\n");
  }

  if (ctx.explicitCompanyNodes.length > 0) {
    parts.push(
      `Comparison across ${ctx.explicitCompanyNodes.map((c) => `[${companyCiteId(c.ticker!)}]`).join(", ")} using the live S&P 500 AI Kalecki–Levy snapshot:`
    );
    for (const c of ctx.explicitCompanyNodes) {
      parts.push(`• ${fmtCompany(c)}`);
    }
    if (ctx.supplyEdges.length > 0) {
      parts.push(
        "",
        "Connected AI supply-chain links:",
        ...ctx.supplyEdges.slice(0, 5).map((e) => `• [${edgeCiteId(e)}] ${e.rationale ?? e.label}.`)
      );
    }
    return parts.join("\n");
  }

  parts.push(
    `Across ${graph.counts.total_companies} AI-classified S&P 500 companies (out of ${graph.sp500_count} S&P 500 constituents):`
  );
  parts.push(
    `• GAAP Unprofitable (${graph.counts.gaap_unprofitable} firms — Net Income < 0 or Operating Income < 0): ${gaapUnprof.map(fmtCompany).join("; ") || "none"}.`
  );
  parts.push(
    `• Kalecki–Levy CapEx Cash Burners (${graph.counts.kl_cash_burner} firms — FCF < 0): ${klCashBurners.map(fmtCompany).join("; ") || "none"}.`
  );
  parts.push(
    `• Kalecki–Levy Distribution Dissavers (${graph.counts.kl_distribution_dissaver} firms — FCF >= 0, KL Net Balance < 0): ${klDissavers.map(fmtCompany).join("; ") || "none"}.`
  );
  parts.push(
    `• Profitable Net Savers: ${graph.counts.profitable_net_saver} firms | Indeterminate: ${graph.counts.indeterminate} firms.`
  );
  return parts.join("\n\n");
}

function verifyStaticGrounding(answer: string, citations: CitationDTO[], graph: GraphPayload) {
  const validCiteIds = new Set(citations.map((c) => c.cite_id));
  const citedIds: string[] = [];
  const unknownCiteIds: string[] = [];
  const citeRe = /\[((?:T|A|E|R|M):[A-Za-z0-9_>:-]+)\]/g;
  let m: RegExpExecArray | null;
  while ((m = citeRe.exec(answer)) !== null) {
    const id = m[1];
    if (!citedIds.includes(id)) citedIds.push(id);
    if (!validCiteIds.has(id) && !unknownCiteIds.includes(id)) {
      unknownCiteIds.push(id);
    }
  }

  const knownTickers = new Set(
    graph.nodes.filter((n) => n.ticker).map((n) => n.ticker!.toUpperCase())
  );
  const fabricatedTickers: string[] = [];
  for (const id of unknownCiteIds) {
    if (id.startsWith("T:")) {
      const t = id.slice(2).toUpperCase();
      if (!knownTickers.has(t)) fabricatedTickers.push(t);
    }
  }

  const notes: string[] = [];
  if (unknownCiteIds.length > 0) {
    notes.push(`Unrecognized citation tag(s): ${unknownCiteIds.join(", ")}`);
  }
  if (citedIds.length === 0 && citations.length > 0) {
    notes.push("Answer omitted inline [T:TICKER] citations.");
  }

  return {
    status: notes.length === 0 ? ("ok" as const) : ("warning" as const),
    cited_ids: citedIds,
    unknown_cite_ids: unknownCiteIds,
    fabricated_tickers: fabricatedTickers,
    ungrounded_numbers: [] as string[],
    misattributed_claims: [] as string[],
    repair_attempted: false,
    notes,
  };
}

export async function staticPostQuery(question: string): Promise<QueryResponse> {
  const t0 = performance.now();
  const [graph, nodesMap] = await Promise.all([loadStaticGraph(), loadStaticNodes()]);
  const tRetrieve0 = performance.now();
  const ctx = retrieveStaticSubgraph(question, graph, nodesMap);
  const traversalMs = Math.round(performance.now() - tRetrieve0);

  const hfToken = getSavedHfToken();
  const hfModel = getSavedHfModel();

  let answer: string;
  let modelId: string;
  let device: string;
  let llmInvoked = false;
  let llmMs = 0;

  if (hfToken) {
    const tLlm0 = performance.now();
    const systemPrompt = [
      "You are a financial GraphRAG analyst for S&P 500 AI companies under the Kalecki-Levy profit equation.",
      "Rules:",
      "1. Answer ONLY using the Verified Graph Facts below. Never invent tickers, numbers, or supply-chain directions.",
      "2. Cite companies using exact inline tags like [T:ORCL], [T:INTC], and edges using [E:NVDA->ORCL].",
      "3. Preserve negative signs exactly (e.g., -$75.66B) and clearly distinguish GAAP Unprofitable, KL CapEx Cash Burner (FCF < 0), and KL Distribution Dissaver (FCF >= 0, KL Net Balance < 0).",
      "4. Be concise, structured, and direct (4-8 sentences or concise bullets).",
    ].join("\n");

    const resp = await fetch(HF_ROUTER_URL, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${hfToken}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        model: hfModel,
        temperature: 0.1,
        max_tokens: 512,
        messages: [
          { role: "system", content: systemPrompt },
          {
            role: "user",
            content: `Verified Graph Facts:\n${ctx.factBlock}\n\nQuestion: ${question}`,
          },
        ],
      }),
    });

    if (!resp.ok) {
      let detail = `HTTP ${resp.status}`;
      try {
        const errJson = (await resp.json()) as { error?: { message?: string } | string };
        if (typeof errJson.error === "string") detail = errJson.error;
        else if (errJson.error?.message) detail = errJson.error.message;
      } catch {
        // ignore
      }
      throw new Error(
        `Hugging Face Router API failed (${detail}). Check your HF API token or switch models in the HF API settings bar.`
      );
    }

    const data = (await resp.json()) as {
      choices?: Array<{ message?: { content?: string } }>;
    };
    const rawContent = data.choices?.[0]?.message?.content?.trim() ?? "";
    // Strip any `<think>...</think>` reasoning block if emitted by Qwen3 models
    answer = rawContent.replace(/<think>[\s\S]*?<\/think>\s*/gi, "").trim();
    if (!answer) {
      throw new Error("Hugging Face Router returned an empty response.");
    }
    llmMs = Math.round(performance.now() - tLlm0);
    modelId = hfModel;
    device = "hf-api";
    llmInvoked = true;
  } else {
    answer = buildDeterministicGroundedAnswer(graph, nodesMap, ctx);
    modelId = "static-graphrag/verified-facts";
    device = "browser";
    llmInvoked = false;
  }

  const grounding = verifyStaticGrounding(answer, ctx.citations, graph);
  const totalMs = Math.max(1, Math.round(performance.now() - t0));
  lastStaticLatencyMs = totalMs;

  return {
    question,
    answer,
    model_id: modelId,
    embed_model_id: "static-graph-index",
    device,
    llm_invoked: llmInvoked,
    citations: ctx.citations,
    grounding,
    subgraph: {
      node_ids: ctx.subgraphNodeIds,
      edge_ids: ctx.subgraphEdgeIds,
      explicit_anchors: ctx.explicitCompanyNodes.map((c) => c.id),
      semantic_anchors: ctx.cohortCompanyNodes.map((c) => c.id),
      insufficient_context: ctx.citations.length === 0,
      insufficient_reason: ctx.citations.length === 0 ? "No matching entities found in snapshot." : null,
    },
    timings: {
      entity_match_ms: 1,
      embed_ms: 0,
      traversal_ms: traversalMs,
      prompt_ms: 1,
      llm_ms: llmMs,
      grounding_ms: 1,
      total_ms: totalMs,
    },
    graph_version: graph.graph_version,
  };
}

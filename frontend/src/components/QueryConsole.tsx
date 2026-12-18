import { useEffect, useState, type FormEvent } from "react";
import { IS_STATIC_PAGES } from "../api/client";
import {
  HF_ROUTER_MODEL_OPTIONS,
  getSavedHfModel,
  getSavedHfToken,
  saveHfModel,
  saveHfToken,
} from "../api/staticRuntime";
import type { CitationDTO } from "../api/types";
import { parseAnswerSegments } from "../lib/citations";
import { useAppStore } from "../state/store";
import { ErrorPanel } from "./ErrorPanel";
import { Badge, Spinner } from "./common";

export const STARTER_QUERIES: string[] = [
  "Which S&P 500 AI companies are GAAP unprofitable or Kalecki-Levy flow negative?",
  "Compare INTC and ORCL under GAAP profitability and Kalecki-Levy CapEx cash flow.",
  "How do ORCL and MSFT CapEx flows connect to upstream suppliers like NVDA and SMCI?",
  "Distinguish distribution dissavers from CapEx cash burners in the S&P 500 AI graph.",
];

export function QueryConsole() {
  const question = useAppStore((s) => s.question);
  const queryValidationError = useAppStore((s) => s.queryValidationError);
  const queryStatus = useAppStore((s) => s.queryStatus);
  const queryStartedAt = useAppStore((s) => s.queryStartedAt);
  const queryResponse = useAppStore((s) => s.queryResponse);
  const queryError = useAppStore((s) => s.queryError);
  const setQuestion = useAppStore((s) => s.setQuestion);
  const submitQuery = useAppStore((s) => s.submitQuery);
  const selectNode = useAppStore((s) => s.selectNode);
  const pollModels = useAppStore((s) => s.pollModels);

  const [elapsedSec, setElapsedSec] = useState(0);
  const [hfTokenInput, setHfTokenInput] = useState<string>(() => (IS_STATIC_PAGES ? getSavedHfToken() : ""));
  const [hfModel, setHfModel] = useState<string>(() => (IS_STATIC_PAGES ? getSavedHfModel() : ""));
  const [hfSavedNotice, setHfSavedNotice] = useState(false);

  useEffect(() => {
    if (queryStatus !== "loading" || !queryStartedAt) {
      setElapsedSec(0);
      return;
    }
    const id = window.setInterval(() => {
      setElapsedSec((Date.now() - queryStartedAt) / 1000);
    }, 200);
    return () => window.clearInterval(id);
  }, [queryStatus, queryStartedAt]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submitQuery();
  };

  const handleCitationClick = (citeId: string, citations: CitationDTO[]) => {
    const match = citations.find((c) => c.cite_id === citeId);
    if (match?.node_id) {
      void selectNode(match.node_id);
      return;
    }
    if (citeId.startsWith("T:")) {
      void selectNode(`company:${citeId.slice(2)}`);
      return;
    }
    if (citeId.startsWith("R:")) {
      void selectNode(`regime:${citeId.slice(2)}`);
      return;
    }
    if (citeId.startsWith("E:")) {
      const target = citeId.slice(2).split("->")[1];
      if (target) void selectNode(`company:${target}`);
    }
  };

  return (
    <section className="query-console" data-testid="query-console">
      <div className="panel-header">
        <h2>Hugging Face GraphRAG Query Console</h2>
      </div>

      {IS_STATIC_PAGES ? (
        <details className="hf-static-config" open={!hfTokenInput}>
          <summary>
            <span>
              Hugging Face Inference API:{" "}
              <strong>{hfTokenInput ? `Connected (${hfModel.split("/").pop()})` : "Built-in Grounded Mode (Optional HF Token)"}</strong>
            </span>
          </summary>
          <div className="hf-static-config-body">
            <p className="hf-static-hint">
              Works out of the box using verified graph facts. Paste a Hugging Face token (saved only in your
              browser&apos;s <code>localStorage</code>, never committed) to generate answers live via{" "}
              <code>router.huggingface.co</code>.
            </p>
            <div className="hf-static-controls">
              <input
                type="password"
                className="hf-token-input"
                placeholder="hf_… (optional Hugging Face API token)"
                value={hfTokenInput}
                onChange={(e) => {
                  setHfTokenInput(e.target.value);
                  setHfSavedNotice(false);
                }}
                aria-label="Hugging Face API token"
              />
              <select
                className="hf-model-select"
                value={hfModel}
                onChange={(e) => {
                  setHfModel(e.target.value);
                  saveHfModel(e.target.value);
                  void pollModels();
                }}
                aria-label="Hugging Face model"
              >
                {HF_ROUTER_MODEL_OPTIONS.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => {
                  saveHfToken(hfTokenInput);
                  saveHfModel(hfModel);
                  setHfSavedNotice(true);
                  void pollModels();
                }}
              >
                Save Key
              </button>
              {hfTokenInput ? (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => {
                    setHfTokenInput("");
                    saveHfToken("");
                    setHfSavedNotice(false);
                    void pollModels();
                  }}
                >
                  Clear
                </button>
              ) : null}
            </div>
            {hfSavedNotice ? (
              <div className="hf-saved-note">Saved in this browser only — next query will call {hfModel}.</div>
            ) : null}
          </div>
        </details>
      ) : null}

      <div className="starter-chips" role="group" aria-label="Starter GraphRAG queries">
        {STARTER_QUERIES.map((sq, idx) => (
          <button
            key={sq}
            type="button"
            className={`starter-chip ${question.trim() === sq ? "active" : ""}`}
            data-testid={`starter-query-${idx}`}
            disabled={queryStatus === "loading"}
            onClick={() => void submitQuery(sq)}
          >
            {sq}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit} className="query-form" noValidate>
        <label htmlFor="graphrag-question-input" className="sr-only">
          Ask a question about S&amp;P 500 AI companies and the Kalecki-Levy profit equation
        </label>
        <textarea
          id="graphrag-question-input"
          rows={3}
          className="query-textarea"
          placeholder="Ask about GAAP unprofitable AI firms, Kalecki–Levy CapEx dissavers, or supply-chain flows…"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
        {queryValidationError ? (
          <div className="validation-alert" role="alert" data-testid="query-validation-error">
            {queryValidationError}
          </div>
        ) : null}
        <div className="query-actions">
          <button
            type="submit"
            className="btn btn-primary"
            disabled={queryStatus === "loading"}
            data-testid="query-submit-btn"
          >
            {queryStatus === "loading"
              ? IS_STATIC_PAGES && hfTokenInput
                ? "Querying Hugging Face API…"
                : "Running GraphRAG…"
              : "Run GraphRAG Query"}
          </button>
        </div>
      </form>

      {queryStatus === "loading" ? (
        <div className="query-loading" data-testid="query-loading">
          <Spinner
            label={
              IS_STATIC_PAGES && hfTokenInput
                ? `Retrieving graph facts & calling Hugging Face Router (${elapsedSec.toFixed(1)}s)…`
                : `Retrieving k-hop subgraph & running local Hugging Face inference (${elapsedSec.toFixed(1)}s)…`
            }
          />
        </div>
      ) : null}

      {queryStatus === "error" && queryError ? (
        <ErrorPanel
          error={queryError}
          title="GraphRAG Inference Failed"
          onRetry={() => void submitQuery()}
        />
      ) : null}

      {queryResponse ? (
        <div className="query-result" data-testid="query-result">
          <div className="result-meta-bar">
            <Badge tone={queryResponse.grounding.status === "ok" ? "success" : "amber"}>
              Grounding: {queryResponse.grounding.status.toUpperCase()}
            </Badge>
            <span className="meta-item">Model: {queryResponse.model_id.split("/").pop()}</span>
            <span className="meta-item">Device: {queryResponse.device}</span>
            <span className="meta-item">Latency: {(queryResponse.timings.total_ms / 1000).toFixed(2)}s</span>
            {queryResponse.grounding.repair_attempted ? (
              <Badge tone="info">1x Repair Applied</Badge>
            ) : null}
          </div>

          {queryResponse.grounding.status === "warning" ? (
            <div className="grounding-warning" role="alert" data-testid="grounding-warning">
              <strong>Grounding Verification Warning:</strong>
              <ul>
                {queryResponse.grounding.notes.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            </div>
          ) : null}

          <div className="answer-prose" data-testid="query-answer">
            {parseAnswerSegments(
              queryResponse.answer,
              queryResponse.grounding.ungrounded_numbers
            ).map((seg, i, allSegs) => {
              if (seg.kind === "cite") {
                return (
                  <button
                    key={`${seg.citeId}-${i}`}
                    type="button"
                    className="cite-chip"
                    data-cite-id={seg.citeId}
                    onClick={() => handleCitationClick(seg.citeId, queryResponse.citations)}
                  >
                    [{seg.citeId}]
                  </button>
                );
              }
              if (seg.kind === "ungrounded") {
                return (
                  <mark key={`ug-${i}`} className="ungrounded-mark" title="Ungrounded metric">
                    {seg.text}
                  </mark>
                );
              }
              const prevIsCite = i > 0 && allSegs[i - 1]?.kind === "cite";
              const displayText =
                prevIsCite && /^\s+[.,;:!?]/.test(seg.text)
                  ? seg.text.replace(/^\s+/, "")
                  : seg.text;
              return <span key={`txt-${i}`}>{displayText}</span>;
            })}
          </div>

          {queryResponse.citations.length > 0 ? (
            <details className="citations-drawer" open>
              <summary>Grounded Citations ({queryResponse.citations.length})</summary>
              <ul className="citations-list">
                {queryResponse.citations.map((c) => (
                  <li key={c.cite_id}>
                    <button
                      type="button"
                      className="cite-chip"
                      onClick={() => handleCitationClick(c.cite_id, queryResponse.citations)}
                    >
                      [{c.cite_id}]
                    </button>
                    <span className="cite-label">{c.label}:</span>{" "}
                    <span className="cite-summary">{c.metrics_summary}</span>
                    {c.fiscal_period_end ? (
                      <span className="cite-prov"> · Period {c.fiscal_period_end} ({c.data_source})</span>
                    ) : null}
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

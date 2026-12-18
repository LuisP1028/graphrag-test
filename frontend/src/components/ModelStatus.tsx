import { IS_STATIC_PAGES } from "../api/client";
import { useAppStore } from "../state/store";
import { Badge } from "./common";

function stateTone(state: string): "success" | "amber" | "danger" | "neutral" {
  if (state === "ready") return "success";
  if (state === "loading") return "amber";
  if (state === "failed") return "danger";
  return "neutral";
}

export function ModelStatus() {
  const models = useAppStore((s) => s.models);

  if (!models) {
    return <div className="model-status-bar">Loading Hugging Face runtime telemetry…</div>;
  }

  const { embedding, llm, memory, last_query_latency_ms } = models;
  const shortEmbed = embedding.model_id.split("/").pop() ?? embedding.model_id;
  const shortLlm = llm.model_id.split("/").pop() ?? llm.model_id;

  return (
    <div className="model-status-bar" data-testid="model-status">
      <div className="model-pill" title={embedding.error ?? embedding.model_id}>
        <span className="model-role">Embed</span>
        <strong>{shortEmbed}</strong>
        <span className="model-dev">{embedding.device}</span>
        <Badge tone={stateTone(embedding.state)}>{embedding.state}</Badge>
      </div>
      <div className="model-pill" title={llm.error ?? llm.model_id}>
        <span className="model-role">LLM</span>
        <strong>{shortLlm}</strong>
        <span className="model-dev">{llm.device}</span>
        <Badge tone={stateTone(llm.state)}>{llm.state}</Badge>
      </div>
      {IS_STATIC_PAGES ? (
        <div className="model-pill">
          <span className="model-role">Mode</span>
          <strong>GitHub Pages Static</strong>
          <Badge tone="info">live snapshot</Badge>
        </div>
      ) : (
        <div className="model-pill">
          <span className="model-role">RAM</span>
          <strong>
            {memory.phys_footprint_mb.toFixed(0)} / {memory.budget_mb} MB
          </strong>
          {memory.mps_driver_mb !== null ? (
            <span className="model-dev">MPS {memory.mps_driver_mb.toFixed(0)} MB</span>
          ) : null}
          <Badge tone={memory.within_budget ? "success" : "danger"}>
            {memory.within_budget ? "in budget" : "over budget"}
          </Badge>
        </div>
      )}
      {last_query_latency_ms !== null ? (
        <div className="model-pill">
          <span className="model-role">Last Query</span>
          <strong>{(last_query_latency_ms / 1000).toFixed(2)}s</strong>
        </div>
      ) : null}
    </div>
  );
}

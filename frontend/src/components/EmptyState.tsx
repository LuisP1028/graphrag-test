import { useAppStore } from "../state/store";
import { RefreshControl } from "./RefreshControl";

export function EmptyState() {
  const models = useAppStore((s) => s.models);

  return (
    <section className="empty-state" data-testid="empty-state">
      <div className="empty-card">
        <h2>No S&amp;P 500 AI Snapshot Ingested Yet</h2>
        <p>
          Fetch live S&amp;P 500 constituent membership from Wikipedia and TTM financial statements
          from Yahoo Finance to construct the Kalecki–Levy knowledge graph and local Hugging Face
          embedding index.
        </p>
        <div className="empty-actions">
          <RefreshControl />
        </div>
        <div className="empty-meta">
          <span>Embedding model: {models?.embedding.model_id ?? "all-MiniLM-L6-v2"}</span>
          <span>LLM: {models?.llm.model_id ?? "Qwen/Qwen2.5-0.5B-Instruct"}</span>
        </div>
      </div>
    </section>
  );
}

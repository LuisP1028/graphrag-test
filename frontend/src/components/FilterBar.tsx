import { useEffect, useState } from "react";
import { applyFilters } from "../lib/filters";
import type { LensFilter } from "../state/persistence";
import { useAppStore } from "../state/store";

export function FilterBar() {
  const graph = useAppStore((s) => s.graph);
  const filters = useAppStore((s) => s.filters);
  const setLens = useAppStore((s) => s.setLens);
  const toggleRole = useAppStore((s) => s.toggleRole);
  const setSearch = useAppStore((s) => s.setSearch);
  const resetFilters = useAppStore((s) => s.resetFilters);

  const [searchDraft, setSearchDraft] = useState(filters.search);

  useEffect(() => {
    setSearchDraft(filters.search);
  }, [filters.search]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (searchDraft !== filters.search) {
        setSearch(searchDraft);
      }
    }, 150);
    return () => window.clearTimeout(timer);
  }, [searchDraft, filters.search, setSearch]);

  if (!graph) return null;

  const filtered = applyFilters(graph.nodes, graph.edges, filters);
  const counts = graph.counts;

  const lensOptions: Array<{ id: LensFilter; label: string; count: number }> = [
    { id: "all", label: "All AI", count: counts.total_companies },
    {
      id: "any_unprofitable",
      label: "Any Unprofitable",
      count:
        counts.gaap_unprofitable + counts.kl_flow_negative - counts.dual_unprofitable,
    },
    { id: "gaap_unprofitable", label: "GAAP Unprofitable", count: counts.gaap_unprofitable },
    { id: "kl_flow_negative", label: "KL Flow Negative", count: counts.kl_flow_negative },
    { id: "profitable_net_saver", label: "Profitable Net Saver", count: counts.profitable_net_saver },
    { id: "indeterminate", label: "Indeterminate", count: counts.indeterminate },
  ];

  return (
    <section className="filter-bar" data-testid="filter-bar">
      <div className="filter-row">
        <div className="chip-group" role="group" aria-label="Profitability lens filter">
          <span className="filter-row-label">Lens</span>
          {lensOptions.map((opt) => (
            <button
              key={opt.id}
              type="button"
              className={`filter-chip ${filters.lens === opt.id ? "active" : ""}`}
              aria-pressed={filters.lens === opt.id}
              onClick={() => setLens(opt.id)}
            >
              <span>{opt.label}</span>
              <span className="chip-count">{opt.count}</span>
            </button>
          ))}
        </div>

        <div className="filter-right">
          <input
            type="search"
            className="search-input"
            placeholder="Filter ticker, name, or sector…"
            aria-label="Filter companies by ticker, name, or sector"
            value={searchDraft}
            onChange={(e) => setSearchDraft(e.target.value)}
          />
          <span className="visible-counter" data-testid="visible-company-count">
            {filtered.visibleCompanyCount}/{filtered.totalCompanyCount} companies
          </span>
          <button type="button" className="btn btn-ghost btn-sm" onClick={resetFilters}>
            Reset
          </button>
        </div>
      </div>

      <div className="filter-row role-row" role="group" aria-label="AI role filter">
        <span className="filter-row-label">AI Role</span>
        {graph.roles.map((role) => {
          const active = filters.roles.includes(role.id);
          return (
            <button
              key={role.id}
              type="button"
              className={`role-chip ${active ? "active" : ""}`}
              aria-pressed={active}
              onClick={() => toggleRole(role.id)}
            >
              {role.label}
            </button>
          );
        })}
      </div>
    </section>
  );
}

#!/usr/bin/env python3
"""Live 10-query memory and MPS driver budget verifier against production server."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx

QUERIES = [
    "Which S&P 500 AI companies are GAAP unprofitable or Kalecki-Levy flow negative?",
    "Compare INTC and ORCL under GAAP profitability and Kalecki-Levy CapEx cash flow.",
    "How do ORCL and MSFT CapEx flows connect to upstream suppliers like NVDA and SMCI?",
    "Distinguish distribution dissavers from CapEx cash burners in the S&P 500 AI graph.",
    "Explain Intel's GAAP net income and free cash flow under the Kalecki-Levy equation.",
    "Is SMCI a Kalecki-Levy cash burner and how does it connect to NVDA?",
    "Summarize CrowdStrike CRWD operating income and Kalecki-Levy classification.",
    "How does NVIDIA NVDA benefit from hyperscaler CapEx spending by ORCL and META?",
    "Explain the macroeconomic Kalecki-Levy profit equation and firm net balance.",
    "Compare AMZN and GOOGL CapEx and free cash flow in the AI infrastructure cycle.",
]


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    port = int(os.getenv("VERIFY_PORT", "8019"))
    base_url = f"http://127.0.0.1:{port}"
    py = os.getenv("PY", sys.executable)

    env = os.environ.copy()
    env["GRAPHRAG_HOST"] = "127.0.0.1"
    env["GRAPHRAG_PORT"] = str(port)
    env["GRAPHRAG_SERVE_FRONTEND"] = "1"

    proc = subprocess.Popen(
        [py, "-m", "graphrag_kl", "serve", "--host", "127.0.0.1", "--port", str(port), "--frontend"],
        cwd=str(root),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    peak_phys = 0.0
    peak_rss = 0.0
    peak_mps_driver = 0.0

    try:
        # Wait up to 90s for health + models ready
        deadline = time.time() + 90.0
        ready = False
        while time.time() < deadline:
            if proc.poll() is not None:
                out = proc.stdout.read() if proc.stdout else ""
                raise RuntimeError(f"Server exited early ({proc.returncode}):\n{out}")
            try:
                r = httpx.get(f"{base_url}/api/health", timeout=5.0)
                if r.status_code == 200:
                    data = r.json()
                    if not data.get("snapshot_ready"):
                        raise RuntimeError("No active snapshot in SQLite DB. Run `make ingest` first.")
                    emb_state = data["models"]["embedding"]["state"]
                    llm_state = data["models"]["llm"]["state"]
                    if emb_state == "failed" or llm_state == "failed":
                        raise RuntimeError(f"Model warmup failed: {json.dumps(data['models'])}")
                    if emb_state == "ready" and llm_state == "ready":
                        ready = True
                        break
            except httpx.HTTPError:
                pass
            time.sleep(1.0)

        if not ready:
            raise TimeoutError("Timed out waiting for local Hugging Face models to reach ready state.")

        results = []
        for idx, q in enumerate(QUERIES, start=1):
            resp = httpx.post(f"{base_url}/api/query", json={"question": q}, timeout=120.0)
            resp.raise_for_status()
            qdata = resp.json()
            ms = httpx.get(f"{base_url}/api/models/status", timeout=5.0).json()
            mem = ms["memory"]
            peak_phys = max(peak_phys, float(mem["phys_footprint_mb"]))
            peak_rss = max(peak_rss, float(mem["rss_mb"]))
            if mem["mps_driver_mb"] is not None:
                peak_mps_driver = max(peak_mps_driver, float(mem["mps_driver_mb"]))

            results.append(
                {
                    "idx": idx,
                    "latency_ms": qdata["timings"]["total_ms"],
                    "grounding": qdata["grounding"]["status"],
                    "cited": qdata["grounding"]["cited_ids"],
                    "phys_mb": mem["phys_footprint_mb"],
                    "mps_driver_mb": mem["mps_driver_mb"],
                    "within_budget": mem["within_budget"],
                }
            )
            print(
                f"[{idx}/10] {qdata['timings']['total_ms']:.0f}ms | "
                f"grounding={qdata['grounding']['status']} | "
                f"phys={mem['phys_footprint_mb']}MB | mps_drv={mem['mps_driver_mb']}MB"
            )
            if not mem["within_budget"]:
                raise AssertionError(f"Memory budget breached at query {idx}: {mem}")

        summary = {
            "status": "ok",
            "peak_phys_footprint_mb": peak_phys,
            "peak_rss_mb": peak_rss,
            "peak_mps_driver_mb": peak_mps_driver,
            "budget_mb": 2560,
            "mps_driver_budget_mb": 1792,
            "queries": results,
        }
        print(json.dumps(summary, indent=2))
        assert peak_phys <= 2560.0, f"Peak phys_footprint {peak_phys} > 2560 MB"
        assert peak_mps_driver <= 1792.0, f"Peak MPS driver {peak_mps_driver} > 1792 MB"
        return 0
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(timeout=10.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5.0)


if __name__ == "__main__":
    raise SystemExit(main())

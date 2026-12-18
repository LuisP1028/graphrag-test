"""Unit tests for Settings 8 GiB guardrails and GraphRAGError envelopes."""

from __future__ import annotations

from pathlib import Path

import pytest

from graphrag_kl.config import Settings
from graphrag_kl.errors import ConfigError, ModelUnavailableError, NoSnapshotError


def test_forbidden_large_models_rejected(tmp_path: Path) -> None:
    for bad_id in ("Qwen/Qwen2.5-Coder-14B-Instruct", "Qwen/Qwen3.5-9B", "meta-llama/Llama-7B"):
        with pytest.raises(ConfigError):
            Settings(
                data_dir=tmp_path,
                db_path=tmp_path / "g.sqlite",
                frontend_dist_dir=tmp_path,
                llm_model_id=bad_id,
            )


def test_invalid_device_and_budget_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        Settings(
            data_dir=tmp_path,
            db_path=tmp_path / "g.sqlite",
            frontend_dist_dir=tmp_path,
            device="cuda",
        )
    with pytest.raises(ConfigError):
        Settings(
            data_dir=tmp_path,
            db_path=tmp_path / "g.sqlite",
            frontend_dist_dir=tmp_path,
            device="mps",
            mps_static_bucket=512,
            prompt_token_budget=640,
        )


def test_error_envelope_structure() -> None:
    err = ModelUnavailableError("HF offline", details={"model": "test"})
    env = err.to_envelope()
    assert err.status_code == 503
    assert env["error"]["code"] == "model_unavailable"
    assert env["error"]["message"] == "HF offline"
    assert env["error"]["hint"]
    assert env["error"]["diagnostic_id"]
    assert NoSnapshotError("empty").status_code == 409

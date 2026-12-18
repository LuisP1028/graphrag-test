"""Structured exception hierarchy with fail-fast HTTP envelopes."""

from __future__ import annotations

from typing import Any
from uuid import uuid4


class GraphRAGError(Exception):
    """Base application error serialized into a structured REST error envelope."""

    status_code: int = 500
    error_code: str = "internal_error"
    default_hint: str = "Inspect server logs for diagnostic details."

    def __init__(
        self,
        message: str,
        *,
        hint: str | None = None,
        details: dict[str, Any] | None = None,
        diagnostic_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint or self.default_hint
        self.details = details or {}
        self.diagnostic_id = diagnostic_id or uuid4().hex[:12]

    def to_envelope(self) -> dict[str, Any]:
        return {
            "error": {
                "code": self.error_code,
                "message": self.message,
                "hint": self.hint,
                "details": self.details,
                "diagnostic_id": self.diagnostic_id,
            }
        }


class ConfigError(GraphRAGError):
    status_code = 500
    error_code = "config_error"
    default_hint = "Verify GRAPHRAG_* configuration and model IDs against host limits."


class TaxonomyError(GraphRAGError):
    status_code = 500
    error_code = "taxonomy_error"
    default_hint = "Fix invalid entries in ai_universe.json or ecosystem_links.json."


class UniverseFetchError(GraphRAGError):
    status_code = 502
    error_code = "universe_fetch_error"
    default_hint = "Check network connectivity to Wikipedia S&P 500 constituents table and retry."


class IngestionDataError(GraphRAGError):
    status_code = 502
    error_code = "ingestion_data_error"
    default_hint = "Live financial extraction failed past the abort threshold; check yfinance connectivity and retry."


class NoSnapshotError(GraphRAGError):
    status_code = 409
    error_code = "no_snapshot"
    default_hint = "Run live ingestion (`python3 -m graphrag_kl ingest` or click Refresh Live Data) first."


class RefreshInProgressError(GraphRAGError):
    status_code = 409
    error_code = "refresh_in_progress"
    default_hint = "A live data refresh is already running; poll the active job status."


class UnknownNodeError(GraphRAGError):
    status_code = 404
    error_code = "unknown_node"
    default_hint = "Select a valid node ID from the active knowledge graph."


class ModelLoadingError(GraphRAGError):
    status_code = 503
    error_code = "model_loading"
    default_hint = "Local Hugging Face models are still warming up; retry shortly."


class ModelUnavailableError(GraphRAGError):
    status_code = 503
    error_code = "model_unavailable"
    default_hint = (
        "Local Hugging Face model loading or inference failed. "
        "Run `make models` or verify local HF cache and device settings."
    )


class LLMBusyError(GraphRAGError):
    status_code = 503
    error_code = "llm_busy"
    default_hint = "The local Hugging Face LLM is busy with another request; retry in a moment."


class PromptBudgetError(GraphRAGError):
    status_code = 500
    error_code = "internal_prompt_budget"
    default_hint = "Prompt token packing exceeded the configured model budget."


class GenerationError(GraphRAGError):
    status_code = 500
    error_code = "generation_failed"
    default_hint = "Local Hugging Face generation raised an unexpected runtime error."

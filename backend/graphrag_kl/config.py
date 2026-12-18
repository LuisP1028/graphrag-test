"""Immutable runtime settings with 8 GiB Apple Silicon memory guardrails."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from graphrag_kl.errors import ConfigError


def _repo_root() -> Path:
    # backend/graphrag_kl/config.py -> repo root is 3 levels up
    return Path(__file__).resolve().parents[2]


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    db_path: Path
    frontend_dist_dir: Path
    host: str = "127.0.0.1"
    port: int = 8000
    embed_model_id: str = "sentence-transformers/all-MiniLM-L6-v2"
    llm_model_id: str = "Qwen/Qwen2.5-0.5B-Instruct"
    device: str = "auto"
    mps_static_bucket: int = 768
    prompt_token_budget: int = 640
    max_new_tokens: int = 256
    max_repair_attempts: int = 1
    llm_lock_timeout_s: float = 30.0
    memory_budget_mb: int = 2560
    mps_driver_budget_mb: int = 1792
    forbidden_model_patterns: tuple[str, ...] = ("14B", "9B", "7B")
    serve_frontend: bool = False
    skip_model_warmup: bool = False

    def __post_init__(self) -> None:
        if not (1 <= self.port <= 65535):
            raise ConfigError(f"Invalid port: {self.port}; expected 1..65535.")
        if self.device not in {"auto", "mps", "cpu"}:
            raise ConfigError(f"Invalid device: {self.device!r}; expected 'auto', 'mps', or 'cpu'.")
        if self.prompt_token_budget < 256:
            raise ConfigError(
                f"prompt_token_budget={self.prompt_token_budget} is below minimum 256 tokens."
            )
        if self.mps_static_bucket < 256:
            raise ConfigError(
                f"mps_static_bucket={self.mps_static_bucket} is below minimum 256 tokens."
            )
        if self.device != "cpu" and self.mps_static_bucket < self.prompt_token_budget:
            raise ConfigError(
                f"mps_static_bucket ({self.mps_static_bucket}) must be >= prompt_token_budget ({self.prompt_token_budget})."
            )
        if not (32 <= self.max_new_tokens <= 512):
            raise ConfigError(f"max_new_tokens={self.max_new_tokens} must be within 32..512.")
        if not (0 <= self.max_repair_attempts <= 3):
            raise ConfigError(f"max_repair_attempts={self.max_repair_attempts} must be within 0..3.")
        if self.llm_lock_timeout_s <= 0:
            raise ConfigError("llm_lock_timeout_s must be positive.")

        llm_upper = self.llm_model_id.upper()
        embed_upper = self.embed_model_id.upper()
        for pat in self.forbidden_model_patterns:
            p = pat.upper()
            if p in llm_upper or p in embed_upper:
                raise ConfigError(
                    f"Model ID violates 8 GiB memory guardrail (matched forbidden pattern {pat!r}): "
                    f"llm={self.llm_model_id!r}, embed={self.embed_model_id!r}."
                )

    @classmethod
    def from_env(
        cls,
        *,
        serve_frontend: bool = False,
        skip_model_warmup: bool = False,
    ) -> "Settings":
        root = _repo_root()
        data_dir = Path(os.getenv("GRAPHRAG_DATA_DIR", str(root / "data"))).expanduser().resolve()
        db_path = Path(
            os.getenv("GRAPHRAG_DB_PATH", str(data_dir / "graphrag.sqlite"))
        ).expanduser().resolve()
        frontend_dist_dir = Path(
            os.getenv("GRAPHRAG_FRONTEND_DIST_DIR", str(root / "frontend" / "dist"))
        ).expanduser().resolve()

        device = os.getenv("GRAPHRAG_DEVICE", "auto").strip().lower()
        default_prompt_budget = 1100 if device == "cpu" else 640

        return cls(
            data_dir=data_dir,
            db_path=db_path,
            frontend_dist_dir=frontend_dist_dir,
            host=os.getenv("GRAPHRAG_HOST", "127.0.0.1").strip(),
            port=int(os.getenv("GRAPHRAG_PORT", "8000")),
            embed_model_id=os.getenv(
                "GRAPHRAG_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
            ).strip(),
            llm_model_id=os.getenv("GRAPHRAG_LLM_MODEL", "Qwen/Qwen2.5-0.5B-Instruct").strip(),
            device=device,
            mps_static_bucket=int(os.getenv("GRAPHRAG_MPS_STATIC_BUCKET", "768")),
            prompt_token_budget=int(
                os.getenv("GRAPHRAG_PROMPT_TOKEN_BUDGET", str(default_prompt_budget))
            ),
            max_new_tokens=int(os.getenv("GRAPHRAG_MAX_NEW_TOKENS", "256")),
            max_repair_attempts=int(os.getenv("GRAPHRAG_MAX_REPAIR_ATTEMPTS", "1")),
            llm_lock_timeout_s=float(os.getenv("GRAPHRAG_LLM_LOCK_TIMEOUT_S", "30.0")),
            memory_budget_mb=int(os.getenv("GRAPHRAG_MEMORY_BUDGET_MB", "2560")),
            mps_driver_budget_mb=int(os.getenv("GRAPHRAG_MPS_DRIVER_BUDGET_MB", "1792")),
            serve_frontend=serve_frontend or _env_bool("GRAPHRAG_SERVE_FRONTEND", False),
            skip_model_warmup=skip_model_warmup or _env_bool("GRAPHRAG_SKIP_MODEL_WARMUP", False),
        )

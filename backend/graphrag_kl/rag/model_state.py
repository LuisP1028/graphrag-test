"""Thread-safe model lifecycle state machine with fail-fast readiness checks."""

from __future__ import annotations

import threading
from typing import Literal

from graphrag_kl.domain.models import ModelInfoDTO
from graphrag_kl.errors import ModelLoadingError, ModelUnavailableError

LifecycleState = Literal["idle", "loading", "ready", "failed"]


class ModelLifecycle:
    """Tracks readiness and diagnostic errors for an individual local HF model."""

    def __init__(self, role: Literal["embedding", "llm"], model_id: str, device: str) -> None:
        self._lock = threading.RLock()
        self.role = role
        self.model_id = model_id
        self.device = device
        self._state: LifecycleState = "idle"
        self._load_ms: float | None = None
        self._error: str | None = None

    def mark_loading(self, *, device: str | None = None) -> None:
        with self._lock:
            if device is not None:
                self.device = device
            self._state = "loading"
            self._error = None

    def mark_ready(self, *, load_ms: float, device: str | None = None) -> None:
        with self._lock:
            if device is not None:
                self.device = device
            self._state = "ready"
            self._load_ms = round(load_ms, 1)
            self._error = None

    def mark_failed(self, error: str) -> None:
        with self._lock:
            self._state = "failed"
            self._error = error

    def require_ready(self) -> None:
        with self._lock:
            if self._state in {"idle", "loading"}:
                raise ModelLoadingError(
                    f"Local {self.role} model {self.model_id!r} is currently {self._state}.",
                    details={"role": self.role, "model_id": self.model_id, "state": self._state},
                )
            if self._state == "failed":
                raise ModelUnavailableError(
                    f"Local {self.role} model {self.model_id!r} failed to load: {self._error}",
                    details={
                        "role": self.role,
                        "model_id": self.model_id,
                        "state": self._state,
                        "cause": self._error,
                    },
                )

    def snapshot(self) -> ModelInfoDTO:
        with self._lock:
            return ModelInfoDTO(
                role=self.role,
                model_id=self.model_id,
                device=self.device,
                state=self._state,
                load_ms=self._load_ms,
                error=self._error,
            )

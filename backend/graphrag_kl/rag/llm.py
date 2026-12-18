"""Compact local Hugging Face LLM singleton with MPS static-768 bucket and generated-only repeat guard."""

from __future__ import annotations

import gc
import threading
import time
from typing import Any

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, LogitsProcessor, LogitsProcessorList

from graphrag_kl.errors import ConfigError, GenerationError, LLMBusyError, ModelUnavailableError, PromptBudgetError
from graphrag_kl.rag.model_state import ModelLifecycle
from graphrag_kl.telemetry import get_logger, log_event

logger = get_logger("graphrag_kl.llm")


def resolve_device(setting: str) -> str:
    """Resolve runtime PyTorch device (`auto | mps | cpu`) failing fast if unavailable."""
    normalized = setting.strip().lower()
    if normalized == "cpu":
        return "cpu"
    mps_ok = hasattr(torch, "mps") and torch.backends.mps.is_available()
    if normalized == "mps":
        if not mps_ok:
            raise ConfigError("GRAPHRAG_DEVICE='mps' requested, but torch.backends.mps.is_available() is False.")
        return "mps"
    if normalized == "auto":
        return "mps" if mps_ok else "cpu"
    raise ConfigError(f"Unsupported device setting {setting!r}; expected 'auto', 'mps', or 'cpu'.")


def prefetch_models(embed_model_id: str, llm_model_id: str) -> None:
    """Download/verify both Hugging Face models in the local cache."""
    from sentence_transformers import SentenceTransformer

    _ = SentenceTransformer(embed_model_id, device="cpu")
    _ = AutoTokenizer.from_pretrained(llm_model_id)
    _ = AutoModelForCausalLM.from_pretrained(llm_model_id)


class GeneratedOnlyRepeatGuard(LogitsProcessor):
    """Prevents n-gram repetition strictly within generated tokens without touching prompt numbers."""

    def __init__(self, prompt_len: int, ngram_size: int = 10) -> None:
        self.prompt_len = int(prompt_len)
        self.ngram_size = max(2, int(ngram_size))

    def __call__(self, input_ids: torch.LongTensor, scores: torch.FloatTensor) -> torch.FloatTensor:
        if input_ids.shape[1] < self.prompt_len + self.ngram_size - 1:
            return scores
        generated = input_ids[:, self.prompt_len :]
        prefix_len = self.ngram_size - 1
        for batch_idx in range(generated.shape[0]):
            seq = generated[batch_idx].tolist()
            if len(seq) < prefix_len:
                continue
            tail = tuple(seq[-prefix_len:])
            banned: list[int] = []
            limit = len(seq) - prefix_len
            for i in range(limit):
                if tuple(seq[i : i + prefix_len]) == tail:
                    banned.append(seq[i + prefix_len])
            if banned:
                scores[batch_idx, banned] = -float("inf")
        return scores


class LLMService:
    """Process-wide singleton for `Qwen/Qwen2.5-0.5B-Instruct` with fixed MPS static-768 bucket."""

    def __init__(
        self,
        model_id: str = "Qwen/Qwen2.5-0.5B-Instruct",
        *,
        device_setting: str = "auto",
        mps_static_bucket: int = 768,
        prompt_token_budget: int = 640,
        max_new_tokens: int = 220,
        lock_timeout_s: float = 30.0,
    ) -> None:
        self.model_id = model_id
        self.device_setting = device_setting
        self.device = resolve_device(device_setting)
        self.mps_static_bucket = mps_static_bucket
        self.prompt_token_budget = prompt_token_budget
        self.max_new_tokens = max_new_tokens
        self.lock_timeout_s = lock_timeout_s
        self.lifecycle = ModelLifecycle("llm", model_id, self.device)
        self._gen_lock = threading.Lock()
        self._tokenizer: Any = None
        self._model: Any = None

    @property
    def tokenizer(self) -> Any:
        self.lifecycle.require_ready()
        return self._tokenizer

    def _cleanup_mps(self) -> None:
        gc.collect()
        if self.device == "mps" and hasattr(torch, "mps"):
            try:
                torch.mps.empty_cache()
            except Exception:
                pass

    def load(self) -> None:
        t0 = time.perf_counter()
        self.lifecycle.mark_loading(device=self.device)
        try:
            dtype = torch.float16 if self.device == "mps" else torch.float32
            tokenizer = AutoTokenizer.from_pretrained(self.model_id)
            tokenizer.padding_side = "left"
            if tokenizer.pad_token_id is None and tokenizer.eos_token_id is not None:
                tokenizer.pad_token_id = tokenizer.eos_token_id

            model = AutoModelForCausalLM.from_pretrained(self.model_id, dtype=dtype)
            model = model.to(self.device)
            model.eval()

            if self.device == "mps":
                # Pre-compile the exact static-768 MPSGraph shape once at startup.
                warm_prompt = tokenizer.apply_chat_template(
                    [{"role": "user", "content": "Warmup"}],
                    tokenize=False,
                    add_generation_prompt=True,
                )
                enc = tokenizer(
                    warm_prompt,
                    return_tensors="pt",
                    padding="max_length",
                    max_length=self.mps_static_bucket,
                    truncation=True,
                )
                enc = {k: v.to(self.device) for k, v in enc.items()}
                with torch.inference_mode():
                    _ = model.generate(
                        **enc,
                        max_new_tokens=1,
                        do_sample=False,
                        repetition_penalty=1.0,
                        cache_implementation="static",
                        pad_token_id=tokenizer.pad_token_id,
                        eos_token_id=tokenizer.eos_token_id,
                    )
                del enc
                self._cleanup_mps()

            self._tokenizer = tokenizer
            self._model = model
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.lifecycle.mark_ready(load_ms=elapsed_ms, device=self.device)
            log_event(
                logger,
                20,
                "llm_model_ready",
                model_id=self.model_id,
                device=self.device,
                load_ms=round(elapsed_ms, 1),
            )
        except Exception as exc:
            self.lifecycle.mark_failed(str(exc))
            log_event(logger, 40, "llm_model_failed", model_id=self.model_id, error=str(exc))
            raise ModelUnavailableError(
                f"Failed to load LLM model {self.model_id!r} on {self.device}: {exc}",
                details={"model_id": self.model_id, "device": self.device},
            ) from exc

    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        max_new_tokens: int | None = None,
    ) -> str:
        self.lifecycle.require_ready()
        if not self._gen_lock.acquire(timeout=self.lock_timeout_s):
            raise LLMBusyError("Timed out waiting for local Hugging Face LLM inference lock.")
        enc: dict[str, Any] | None = None
        output_ids: Any = None
        try:
            tokenizer = self._tokenizer
            model = self._model
            if tokenizer is None or model is None:
                raise ModelUnavailableError(f"LLM {self.model_id!r} is not initialized.")

            rendered = tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )
            raw_ids = tokenizer.encode(rendered, add_special_tokens=False)
            max_allowed = self.mps_static_bucket if self.device == "mps" else max(self.prompt_token_budget, 1280)
            if len(raw_ids) > max_allowed:
                raise PromptBudgetError(
                    f"Prompt length {len(raw_ids)} exceeds static bucket limit {max_allowed}.",
                    details={"prompt_tokens": len(raw_ids), "limit": max_allowed},
                )

            if self.device == "mps":
                enc = tokenizer(
                    rendered,
                    return_tensors="pt",
                    padding="max_length",
                    max_length=self.mps_static_bucket,
                    truncation=True,
                )
            else:
                enc = tokenizer(rendered, return_tensors="pt")

            enc = {k: v.to(self.device) for k, v in enc.items()}
            prompt_len = int(enc["input_ids"].shape[1])
            gen_tokens = max_new_tokens or self.max_new_tokens
            logits_processor = LogitsProcessorList([GeneratedOnlyRepeatGuard(prompt_len, ngram_size=10)])

            gen_kwargs: dict[str, Any] = {
                "max_new_tokens": gen_tokens,
                "do_sample": False,
                "repetition_penalty": 1.0,
                "pad_token_id": tokenizer.pad_token_id,
                "eos_token_id": tokenizer.eos_token_id,
                "logits_processor": logits_processor,
            }
            if self.device == "mps":
                gen_kwargs["cache_implementation"] = "static"

            with torch.inference_mode():
                output_ids = model.generate(**enc, **gen_kwargs)

            generated_slice = output_ids[0, prompt_len:]
            text = tokenizer.decode(generated_slice, skip_special_tokens=True).strip()
            return text
        except (PromptBudgetError, ModelUnavailableError, LLMBusyError):
            raise
        except Exception as exc:
            raise GenerationError(
                f"Local LLM generation failed: {exc}",
                details={"model_id": self.model_id, "device": self.device},
            ) from exc
        finally:
            if output_ids is not None:
                del output_ids
            if enc is not None:
                del enc
            self._cleanup_mps()
            self._gen_lock.release()

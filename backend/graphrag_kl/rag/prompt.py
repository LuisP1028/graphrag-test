"""Priority-ordered token-budget prompt packer and 1-shot corrective repair prompt builder."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from graphrag_kl.rag.facts import FactLine, FactSet

SYSTEM_PROMPT = (
    "You are a factual financial GraphRAG assistant for the S&P 500 AI Kalecki-Levy knowledge graph.\n"
    "Rules:\n"
    "1. Answer in 2-4 plain-English sentences using ONLY the provided FACTS.\n"
    "2. Copy every dollar figure, percentage, and minus sign verbatim from FACTS.\n"
    "3. Keep each company's metrics strictly attached to that company.\n"
    "4. End each sentence with the exact bracketed tag copied from the FACTS line you used, such as [T:INTC], [A:gaap_unprofitable], [E:NVDA->ORCL], or [M:identity]."
)

FEW_SHOT_USER = (
    "FACTS:\n"
    "[M:identity] Macro Kalecki-Levy profit identity: Π = I + D - Sh - Sg - Sf. Firm KL_Net_Balance = OCF - CapEx - Distributions = FCF - Distributions.\n"
    "QUESTION: What is the firm Kalecki-Levy net balance formula?"
)

FEW_SHOT_ASSISTANT = (
    "Firm KL_Net_Balance equals OCF minus CapEx minus Distributions, or FCF minus Distributions [M:identity]."
)


@dataclass(frozen=True)
class PromptBundle:
    messages: list[dict[str, str]]
    selected_lines: tuple[FactLine, ...]
    token_count: int


def _count_tokens(messages: list[dict[str, str]], tokenizer: Any) -> int:
    if hasattr(tokenizer, "apply_chat_template"):
        rendered = tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )
        return len(tokenizer.encode(rendered, add_special_tokens=False))
    return sum(len(m["content"].split()) * 2 for m in messages)


def build_messages(
    question: str,
    factset: FactSet,
    unmatched_entities: list[str],
    tokenizer: Any,
    *,
    budget: int = 640,
    max_lines: int = 9,
) -> PromptBundle:
    """Pack FactLines in strict (-priority, insertion_index) order within token budget."""
    ordered = sorted(factset.lines, key=lambda fl: (-fl.priority, fl.insertion_index))
    selected: list[FactLine] = []

    unknown_note = ""
    if unmatched_entities:
        unknown_note = (
            f"\nUNMATCHED ENTITIES (not in S&P 500 AI graph; state they are absent): "
            f"{', '.join(unmatched_entities)}"
        )

    def _make_messages(lines: list[FactLine]) -> list[dict[str, str]]:
        facts_block = "\n".join(fl.text for fl in lines)
        user_content = f"FACTS:\n{facts_block}{unknown_note}\nQUESTION: {question}"
        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": FEW_SHOT_USER},
            {"role": "assistant", "content": FEW_SHOT_ASSISTANT},
            {"role": "user", "content": user_content},
        ]

    for fl in ordered:
        if len(selected) >= max_lines:
            break
        trial = selected + [fl]
        tok_cnt = _count_tokens(_make_messages(trial), tokenizer)
        if tok_cnt <= budget:
            selected.append(fl)

    if not selected and ordered:
        selected.append(ordered[0])

    messages = _make_messages(selected)
    final_tokens = _count_tokens(messages, tokenizer)
    return PromptBundle(
        messages=messages,
        selected_lines=tuple(selected),
        token_count=final_tokens,
    )


def build_repair_messages(
    question: str,
    selected_lines: tuple[FactLine, ...],
    errors: list[str],
    tokenizer: Any,
    *,
    budget: int = 640,
) -> PromptBundle:
    """Build a focused 1-shot corrective prompt listing exact grounding defects."""
    ordered = list(selected_lines)
    err_block = "; ".join(errors[:4])

    def _make_messages(lines: list[FactLine]) -> list[dict[str, str]]:
        facts_block = "\n".join(fl.text for fl in lines)
        user_content = (
            f"FACTS:\n{facts_block}\n"
            f"QUESTION: {question}\n"
            f"CORRECTION REQUIRED: Your previous draft failed grounding checks ({err_block}). "
            "Rewrite concisely in 2-4 sentences using ONLY numbers and canonical [T:...]/[A:...]/[E:...]/[M:identity] tags copied verbatim from FACTS, keeping each company's numbers strictly attached to that company."
        )
        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": FEW_SHOT_USER},
            {"role": "assistant", "content": FEW_SHOT_ASSISTANT},
            {"role": "user", "content": user_content},
        ]

    packed: list[FactLine] = []
    for fl in ordered:
        trial = packed + [fl]
        if _count_tokens(_make_messages(trial), tokenizer) <= budget:
            packed.append(fl)
    if not packed and ordered:
        packed.append(ordered[0])

    messages = _make_messages(packed)
    return PromptBundle(
        messages=messages,
        selected_lines=tuple(packed),
        token_count=_count_tokens(messages, tokenizer),
    )

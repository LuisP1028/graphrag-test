"""Sign-aware, entity-attribution-aware, fabricated-ticker-aware GraphRAG grounding validator."""

from __future__ import annotations

import re

from graphrag_kl.domain.models import GroundingDTO
from graphrag_kl.rag.entities import DOMAIN_UPPER_STOPWORDS, SCALE_STOPWORDS
from graphrag_kl.rag.facts import FactLine, FactSet, extract_numeric_keys

_CITE_TAG_RE = re.compile(r"\[((?:T|A|E|R|M):[A-Za-z0-9_>:-]+)\]")
_BARE_TICKER_BRACKET_RE = re.compile(r"\[([A-Z]{2,5}(?:-[A-Z])?)\]")
_UPPER_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_>:/])([A-Z]{2,5}(?:-[A-Z])?)(?![A-Za-z0-9_])")


def normalize_safe_citations(answer: str, packed_lines: tuple[FactLine, ...]) -> str:
    """Convert bare `[TICKER]` tags to `[T:TICKER]` strictly when `T:TICKER` is in packed_lines."""
    packed_tickers = {fl.ticker for fl in packed_lines if fl.ticker and fl.cite_id == f"T:{fl.ticker}"}

    def _repl(match: re.Match[str]) -> str:
        sym = match.group(1)
        if sym in packed_tickers:
            return f"[T:{sym}]"
        return match.group(0)

    return _BARE_TICKER_BRACKET_RE.sub(_repl, answer)


def _strip_citations(text: str) -> str:
    return _CITE_TAG_RE.sub(" ", text)


def validate(
    answer: str,
    factset: FactSet,
    packed_lines: tuple[FactLine, ...],
    *,
    known_ai_tickers: frozenset[str],
    allowed_non_ai_tickers: frozenset[str] = frozenset(),
    company_aliases: dict[str, tuple[str, ...]] | None = None,
) -> GroundingDTO:
    """Validate citation tags, fabricated tickers, sign-accurate numbers, and per-sentence attribution."""
    norm_answer = normalize_safe_citations(answer, packed_lines)

    cited_ids: list[str] = []
    unknown_cite_ids: list[str] = []
    seen_cited: set[str] = set()
    seen_unknown: set[str] = set()

    for m in _CITE_TAG_RE.finditer(norm_answer):
        cid = m.group(1)
        if cid in factset.valid_cite_ids:
            if cid not in seen_cited:
                seen_cited.add(cid)
                cited_ids.append(cid)
        else:
            if cid not in seen_unknown:
                seen_unknown.add(cid)
                unknown_cite_ids.append(cid)

    # Check unknown bare bracket tags like [DQL] or [ID:ORCL]
    for m in re.finditer(r"\[([^\]]+)\]", norm_answer):
        inner = m.group(1).strip()
        if _CITE_TAG_RE.fullmatch(f"[{inner}]"):
            continue
        if inner not in seen_unknown:
            seen_unknown.add(inner)
            unknown_cite_ids.append(inner)

    # Fabricated ticker detection (outside bracketed citation tags)
    prose_only = _strip_citations(norm_answer)
    allowed_upper = known_ai_tickers | allowed_non_ai_tickers | DOMAIN_UPPER_STOPWORDS | SCALE_STOPWORDS
    fabricated_tickers: list[str] = []
    seen_fab: set[str] = set()
    for m in _UPPER_TOKEN_RE.finditer(prose_only):
        tok = m.group(1)
        if tok not in allowed_upper and tok not in seen_fab:
            seen_fab.add(tok)
            fabricated_tickers.append(tok)

    # Sign-aware numeric grounding against packed FactLines
    packed_numbers: set[str] = set()
    for fl in packed_lines:
        packed_numbers.update(fl.numbers)
    answer_numbers = extract_numeric_keys(prose_only)
    ungrounded_numbers = sorted(answer_numbers - packed_numbers)

    # Per-sentence single-entity attribution check
    misattributed_claims: list[str] = []
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", norm_answer) if s.strip()]
    for sent in sentences:
        sent_nums = extract_numeric_keys(_strip_citations(sent))
        if not sent_nums:
            continue
        mentioned_tickers: set[str] = set()
        for m in _CITE_TAG_RE.finditer(sent):
            cid = m.group(1)
            if cid.startswith("T:"):
                mentioned_tickers.add(cid[2:])
        for m in _UPPER_TOKEN_RE.finditer(_strip_citations(sent)):
            tok = m.group(1)
            if tok in known_ai_tickers:
                mentioned_tickers.add(tok)
        if company_aliases:
            sent_lower = sent.lower()
            for ticker, aliases in company_aliases.items():
                for alias in aliases:
                    if len(alias) >= 4 and re.search(rf"(?<![A-Za-z0-9]){re.escape(alias.lower())}(?![A-Za-z0-9])", sent_lower):
                        mentioned_tickers.add(ticker)

        if len(mentioned_tickers) == 1:
            only_ticker = next(iter(mentioned_tickers))
            single_owner_lines = [
                fl for fl in packed_lines if fl.owner_tickers == frozenset({only_ticker})
            ]
            if single_owner_lines:
                owner_nums: set[str] = set()
                for fl in single_owner_lines:
                    owner_nums.update(fl.numbers)
                bad_nums = sorted(sent_nums - owner_nums)
                for bn in bad_nums:
                    claim = f"{only_ticker} attributed {bn}"
                    if claim not in misattributed_claims:
                        misattributed_claims.append(claim)

    notes: list[str] = []
    if not cited_ids:
        notes.append("Response did not include any valid inline graph citation tags.")
    if unknown_cite_ids:
        notes.append(f"Unknown citation tags: {', '.join(unknown_cite_ids)}")
    if fabricated_tickers:
        notes.append(f"Unrecognized ticker symbols: {', '.join(fabricated_tickers)}")
    if ungrounded_numbers:
        notes.append(f"Numbers not grounded in retrieved context (check signs/values): {', '.join(ungrounded_numbers)}")
    if misattributed_claims:
        notes.append(f"Cross-entity metric attribution mismatch: {'; '.join(misattributed_claims)}")

    ok = (
        len(cited_ids) > 0
        and not unknown_cite_ids
        and not fabricated_tickers
        and not ungrounded_numbers
        and not misattributed_claims
    )

    return GroundingDTO(
        status="ok" if ok else "warning",
        cited_ids=cited_ids,
        unknown_cite_ids=unknown_cite_ids,
        fabricated_tickers=fabricated_tickers,
        ungrounded_numbers=ungrounded_numbers,
        misattributed_claims=misattributed_claims,
        repair_attempted=False,
        notes=notes,
    )

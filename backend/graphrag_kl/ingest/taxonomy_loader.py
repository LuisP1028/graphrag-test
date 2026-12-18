"""Loader and strict validator for curated S&P 500 AI taxonomy and ecosystem links."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from graphrag_kl.domain.models import RoleDefinitionDTO, RoleId
from graphrag_kl.errors import TaxonomyError

EXPECTED_ROLE_IDS: frozenset[str] = frozenset(
    {
        "ai_semiconductors",
        "hyperscalers_cloud",
        "ai_servers_networking",
        "enterprise_ai_software",
        "ai_security_data",
    }
)


@dataclass(frozen=True)
class TaxonomyCompanyEntry:
    ticker: str
    primary_role: RoleId
    secondary_roles: tuple[RoleId, ...]
    aliases: tuple[str, ...]
    rationale: str


@dataclass(frozen=True)
class SupplyLinkEntry:
    source: str
    target: str
    rationale: str
    source_url: str


@dataclass(frozen=True)
class EcosystemLinkEntry:
    source: str
    target: str
    relation: str
    rationale: str
    source_url: str


@dataclass(frozen=True)
class TaxonomyBundle:
    roles: dict[RoleId, RoleDefinitionDTO]
    companies: dict[str, TaxonomyCompanyEntry]
    supplies_or_depends_on: tuple[SupplyLinkEntry, ...]
    ai_ecosystem_links: tuple[EcosystemLinkEntry, ...]


def _is_http_url(url: str) -> bool:
    u = url.strip().lower()
    return u.startswith("http://") or u.startswith("https://")


def validate_taxonomy(universe_raw: dict[str, Any], links_raw: dict[str, Any]) -> TaxonomyBundle:
    """Validate curated AI roles, companies, and ecosystem links; raise TaxonomyError on defect."""
    raw_roles = universe_raw.get("roles")
    if not isinstance(raw_roles, list):
        raise TaxonomyError("ai_universe.json missing 'roles' list.")

    roles: dict[RoleId, RoleDefinitionDTO] = {}
    for item in raw_roles:
        if not isinstance(item, dict):
            raise TaxonomyError("Role entry must be an object.")
        rid = str(item.get("id", "")).strip()
        if rid not in EXPECTED_ROLE_IDS:
            raise TaxonomyError(f"Unexpected role id {rid!r}; expected one of {sorted(EXPECTED_ROLE_IDS)}.")
        if rid in roles:
            raise TaxonomyError(f"Duplicate role id {rid!r}.")
        label = str(item.get("label", "")).strip()
        desc = str(item.get("description", "")).strip()
        if not label or not desc:
            raise TaxonomyError(f"Role {rid!r} must have non-empty label and description.")
        roles[rid] = RoleDefinitionDTO(id=rid, label=label, description=desc)  # type: ignore[arg-type]

    if set(roles.keys()) != EXPECTED_ROLE_IDS:
        missing = sorted(EXPECTED_ROLE_IDS - set(roles.keys()))
        raise TaxonomyError(f"Missing canonical AI roles: {missing}.")

    raw_companies = universe_raw.get("companies")
    if not isinstance(raw_companies, list) or not raw_companies:
        raise TaxonomyError("ai_universe.json missing non-empty 'companies' list.")

    companies: dict[str, TaxonomyCompanyEntry] = {}
    for item in raw_companies:
        if not isinstance(item, dict):
            raise TaxonomyError("Company taxonomy entry must be an object.")
        ticker = str(item.get("ticker", "")).strip().upper().replace(".", "-")
        if not ticker:
            raise TaxonomyError("Company taxonomy entry missing ticker.")
        if ticker in companies:
            raise TaxonomyError(f"Duplicate company ticker {ticker!r} in ai_universe.json.")
        primary = str(item.get("primary_role", "")).strip()
        if primary not in roles:
            raise TaxonomyError(f"Company {ticker} has unknown primary_role {primary!r}.")
        sec_raw = item.get("secondary_roles", [])
        if not isinstance(sec_raw, list):
            raise TaxonomyError(f"Company {ticker} secondary_roles must be a list.")
        sec_roles: list[RoleId] = []
        for s in sec_raw:
            sr = str(s).strip()
            if sr not in roles:
                raise TaxonomyError(f"Company {ticker} has unknown secondary_role {sr!r}.")
            if sr != primary and sr not in sec_roles:
                sec_roles.append(sr)  # type: ignore[arg-type]
        aliases_raw = item.get("aliases", [])
        if not isinstance(aliases_raw, list):
            raise TaxonomyError(f"Company {ticker} aliases must be a list.")
        aliases = tuple(str(a).strip() for a in aliases_raw if str(a).strip())
        rationale = str(item.get("rationale", "")).strip()
        if not rationale:
            raise TaxonomyError(f"Company {ticker} must have a non-empty rationale.")
        companies[ticker] = TaxonomyCompanyEntry(
            ticker=ticker,
            primary_role=primary,  # type: ignore[arg-type]
            secondary_roles=tuple(sec_roles),
            aliases=aliases,
            rationale=rationale,
        )

    supplies_raw = links_raw.get("supplies_or_depends_on")
    eco_raw = links_raw.get("ai_ecosystem_links")
    if not isinstance(supplies_raw, list) or not isinstance(eco_raw, list):
        raise TaxonomyError("ecosystem_links.json must include lists 'supplies_or_depends_on' and 'ai_ecosystem_links'.")

    supplies: list[SupplyLinkEntry] = []
    for entry in supplies_raw:
        if not isinstance(entry, dict):
            raise TaxonomyError("Supply link entry must be an object.")
        src = str(entry.get("source", "")).strip().upper().replace(".", "-")
        dst = str(entry.get("target", "")).strip().upper().replace(".", "-")
        rationale = str(entry.get("rationale", "")).strip()
        source_url = str(entry.get("source_url", "")).strip()
        if src == dst:
            raise TaxonomyError(f"Self-loop detected in supplies_or_depends_on: {src}.")
        if src not in companies or dst not in companies:
            raise TaxonomyError(f"Supply link {src}->{dst} references ticker outside ai_universe.json.")
        if not rationale:
            raise TaxonomyError(f"Supply link {src}->{dst} missing rationale.")
        if not _is_http_url(source_url):
            raise TaxonomyError(f"Supply link {src}->{dst} has invalid source_url {source_url!r}.")
        supplies.append(SupplyLinkEntry(source=src, target=dst, rationale=rationale, source_url=source_url))

    eco_links: list[EcosystemLinkEntry] = []
    allowed_relations = {"partner", "competitor", "platform"}
    for entry in eco_raw:
        if not isinstance(entry, dict):
            raise TaxonomyError("Ecosystem link entry must be an object.")
        src = str(entry.get("source", "")).strip().upper().replace(".", "-")
        dst = str(entry.get("target", "")).strip().upper().replace(".", "-")
        relation = str(entry.get("relation", "")).strip().lower()
        rationale = str(entry.get("rationale", "")).strip()
        source_url = str(entry.get("source_url", "")).strip()
        if src == dst:
            raise TaxonomyError(f"Self-loop detected in ai_ecosystem_links: {src}.")
        if src not in companies or dst not in companies:
            raise TaxonomyError(f"Ecosystem link {src}->{dst} references ticker outside ai_universe.json.")
        if relation not in allowed_relations:
            raise TaxonomyError(f"Ecosystem link {src}->{dst} has invalid relation {relation!r}.")
        if not rationale:
            raise TaxonomyError(f"Ecosystem link {src}->{dst} missing rationale.")
        if not _is_http_url(source_url):
            raise TaxonomyError(f"Ecosystem link {src}->{dst} has invalid source_url {source_url!r}.")
        eco_links.append(
            EcosystemLinkEntry(
                source=src,
                target=dst,
                relation=relation,
                rationale=rationale,
                source_url=source_url,
            )
        )

    return TaxonomyBundle(
        roles=roles,
        companies=companies,
        supplies_or_depends_on=tuple(supplies),
        ai_ecosystem_links=tuple(eco_links),
    )


def load_taxonomy(taxonomy_dir: Path | None = None) -> TaxonomyBundle:
    base = taxonomy_dir or (Path(__file__).resolve().parent / "taxonomy")
    universe_path = base / "ai_universe.json"
    links_path = base / "ecosystem_links.json"
    try:
        universe_raw = json.loads(universe_path.read_text(encoding="utf-8"))
        links_raw = json.loads(links_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise TaxonomyError(f"Failed to read taxonomy JSON files from {base}: {exc}") from exc
    return validate_taxonomy(universe_raw, links_raw)

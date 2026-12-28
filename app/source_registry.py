"""Curated allow-list for official government recruitment discovery entry points.

This module validates URLs only; it does not fetch pages or declare vacancies
verified. Human review and a primary notification are required before publishing
a job record.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY = ROOT / "data" / "official_sources.json"
ALLOWED_SOURCE_TYPES = {
    "primary_recruitment_authority",
    "government_publication",
    "official_directory",
    "official_discovery_platform",
}


class SourceRegistryError(ValueError):
    """Raised when the curated official-source registry is invalid."""


@dataclass(frozen=True)
class OfficialSource:
    id: str
    name: str
    authority: str
    source_type: str
    discovery_url: str
    allowed_document_hosts: tuple[str, ...]
    ingestion_mode: str
    last_verified_on: date
    verification_note: str


def _https_host(url: str) -> str:
    try:
        parts = urlsplit(url)
        port = parts.port
    except (TypeError, ValueError) as exc:
        raise SourceRegistryError("URL is malformed") from exc

    if parts.scheme != "https" or not parts.hostname:
        raise SourceRegistryError("Only absolute HTTPS URLs are accepted")
    if parts.username is not None or parts.password is not None:
        raise SourceRegistryError("URLs containing credentials are not accepted")
    if port not in (None, 443):
        raise SourceRegistryError("Non-standard HTTPS ports are not accepted")
    return parts.hostname.rstrip(".").lower()


def load_source_registry(path: str | Path | None = None) -> tuple[OfficialSource, ...]:
    """Load and validate the checked-in source allow-list."""
    registry_path = Path(path) if path is not None else DEFAULT_REGISTRY
    try:
        payload = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SourceRegistryError(f"Could not read source registry: {exc}") from exc

    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise SourceRegistryError("Unsupported or missing source registry schema_version")
    if not isinstance(payload.get("sources"), list):
        raise SourceRegistryError("sources must be a list")

    sources: list[OfficialSource] = []
    seen_ids: set[str] = set()
    for item in payload["sources"]:
        if not isinstance(item, dict):
            raise SourceRegistryError("Each source entry must be an object")

        required_text = (
            "id", "name", "authority", "source_type", "discovery_url",
            "ingestion_mode", "last_verified_on", "verification_note",
        )
        if any(not isinstance(item.get(key), str) or not item[key].strip() for key in required_text):
            raise SourceRegistryError("Every source must contain all required non-empty text fields")

        source_id = item["id"].strip()
        if source_id in seen_ids:
            raise SourceRegistryError(f"Duplicate source id: {source_id}")
        seen_ids.add(source_id)

        source_type = item["source_type"].strip()
        if source_type not in ALLOWED_SOURCE_TYPES:
            raise SourceRegistryError(f"Unsupported source_type for {source_id}")

        hosts = item.get("allowed_document_hosts")
        if not isinstance(hosts, list) or not hosts:
            raise SourceRegistryError(f"{source_id} must have at least one allowed document host")
        normalized_hosts: list[str] = []
        for host in hosts:
            if not isinstance(host, str) or not host or host != host.strip().lower():
                raise SourceRegistryError(f"Invalid exact host entry for {source_id}")
            parsed_host = _https_host(f"https://{host}")
            if parsed_host != host or "/" in host:
                raise SourceRegistryError(f"Invalid exact host entry for {source_id}")
            if host not in normalized_hosts:
                normalized_hosts.append(host)

        discovery_host = _https_host(item["discovery_url"])
        if discovery_host not in normalized_hosts:
            raise SourceRegistryError(
                f"Discovery URL host for {source_id} is not in allowed_document_hosts"
            )

        try:
            verified_on = date.fromisoformat(item["last_verified_on"].strip())
        except ValueError as exc:
            raise SourceRegistryError(f"Invalid last_verified_on for {source_id}") from exc

        ingestion_mode = item["ingestion_mode"].strip()
        if ingestion_mode != "manual_review_only":
            raise SourceRegistryError("New sources must remain manual_review_only")

        sources.append(
            OfficialSource(
                id=source_id,
                name=item["name"].strip(),
                authority=item["authority"].strip(),
                source_type=source_type,
                discovery_url=item["discovery_url"].strip(),
                allowed_document_hosts=tuple(normalized_hosts),
                ingestion_mode=ingestion_mode,
                last_verified_on=verified_on,
                verification_note=item["verification_note"].strip(),
            )
        )

    return tuple(sources)


def get_source(source_id: str, sources: tuple[OfficialSource, ...] | None = None) -> OfficialSource:
    """Return a source by its stable registry id."""
    for source in sources if sources is not None else load_source_registry():
        if source.id == source_id:
            return source
    raise KeyError(f"Unknown official source id: {source_id}")


def is_allowed_document_url(
    source_id: str,
    candidate_url: str,
    sources: tuple[OfficialSource, ...] | None = None,
) -> bool:
    """Check HTTPS and exact-host membership; redirects must be checked separately."""
    source = get_source(source_id, sources)
    try:
        host = _https_host(candidate_url)
    except SourceRegistryError:
        return False
    return host in source.allowed_document_hosts

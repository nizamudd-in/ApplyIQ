import hashlib
import re

from app.schemas.discovery import DiscoveredJobItem
from app.services.job_service import normalize_job_url


def _norm_text(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (value or "").lower())
    return " ".join(cleaned.split())


def compute_job_fingerprint(*, canonical_url: str, company: str, title: str, location: str) -> str:
    if canonical_url:
        raw = f"url:{canonical_url}"
    else:
        raw = f"ctl:{_norm_text(company)}|{_norm_text(title)}|{_norm_text(location)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _composite_key(item: DiscoveredJobItem) -> str | None:
    company = _norm_text(item.company)
    title = _norm_text(item.title)
    if not company or not title:
        return None
    location = _norm_text(item.location)
    return f"{company}|{title}|{location}"


def merge_and_deduplicate_jobs(
    items: list[DiscoveredJobItem],
) -> tuple[list[DiscoveredJobItem], int]:
    """Merge and deduplicate discovered jobs across providers.

    Deduplicates by canonical URL first, then by normalized (company, title, location).
    Preserves all provider labels and metadata when merging duplicates.
    """
    merged: list[DiscoveredJobItem] = []
    by_url: dict[str, int] = {}
    by_ctl: dict[str, int] = {}
    duplicates_removed = 0

    for item in items:
        canon = normalize_job_url(item.canonical_url or item.source_url)
        item_copy = item.model_copy(deep=True)
        item_copy.canonical_url = canon
        if not item_copy.fingerprint:
            item_copy.fingerprint = compute_job_fingerprint(
                canonical_url=canon,
                company=item_copy.company,
                title=item_copy.title,
                location=item_copy.location,
            )

        ctl_key = _composite_key(item_copy)
        existing_idx: int | None = None
        if canon and canon in by_url:
            existing_idx = by_url[canon]
        elif ctl_key and ctl_key in by_ctl:
            existing_idx = by_ctl[ctl_key]

        if existing_idx is None:
            idx = len(merged)
            merged.append(item_copy)
            if canon:
                by_url[canon] = idx
            if ctl_key:
                by_ctl[ctl_key] = idx
            continue

        duplicates_removed += 1
        existing = merged[existing_idx]

        for p in item_copy.providers:
            if p not in existing.providers:
                existing.providers.append(p)
        for lbl in item_copy.source_labels:
            if lbl and lbl not in existing.source_labels:
                existing.source_labels.append(lbl)
        for k, v in item_copy.provider_metadata.items():
            if k not in existing.provider_metadata:
                existing.provider_metadata[k] = v

        if len(item_copy.description.strip()) > len(existing.description.strip()):
            existing.description = item_copy.description
        if not existing.company and item_copy.company:
            existing.company = item_copy.company
        if not existing.location and item_copy.location:
            existing.location = item_copy.location
        if not existing.employment_type and item_copy.employment_type:
            existing.employment_type = item_copy.employment_type
        if not existing.work_mode and item_copy.work_mode:
            existing.work_mode = item_copy.work_mode
        if not existing.experience_level and item_copy.experience_level:
            existing.experience_level = item_copy.experience_level
        if not existing.posted_at and item_copy.posted_at:
            existing.posted_at = item_copy.posted_at
        if not existing.source_url and item_copy.source_url:
            existing.source_url = item_copy.source_url
        if not existing.canonical_url and canon:
            existing.canonical_url = canon
            by_url[canon] = existing_idx
        if ctl_key and ctl_key not in by_ctl:
            by_ctl[ctl_key] = existing_idx

    return merged, duplicates_removed

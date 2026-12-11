import asyncio
import re
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings
from app.schemas.discovery import (
    DiscoveredJobItem,
    DiscoverySearchRequest,
    ProviderExecutionReport,
)
from app.services.discovery.deduplication import compute_job_fingerprint
from app.services.job_service import normalize_job_url

ATS_DOMAIN_CLAUSE = (
    "(site:boards.greenhouse.io OR site:jobs.lever.co OR site:jobs.ashbyhq.com "
    "OR site:apply.workable.com OR inurl:careers OR inurl:jobs)"
)

NON_JOB_PATH_PATTERNS = (
    "/blog/",
    "/news/",
    "/press/",
    "/about",
    "/pricing",
    "/login",
    "/signin",
    "/tag/",
    "/category/",
)

JOB_SIGNAL_KEYWORDS = (
    "responsibilities",
    "requirements",
    "qualifications",
    "apply",
    "experience",
    "skills",
    "full-time",
    "part-time",
    "internship",
    "remote",
    "salary",
    "compensation",
    "what you'll do",
    "who you are",
)

ATS_HOST_HINTS = (
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "workable.com",
    "myworkdayjobs.com",
    "smartrecruiters.com",
    "icims.com",
    "bamboohr.com",
    "zohorecruit",
)


def build_firecrawl_search_queries(
    *,
    expanded_queries: list[str],
    request: DiscoverySearchRequest,
) -> list[str]:
    """Construct independent Firecrawl search queries targeting career pages & ATS boards."""
    terms = expanded_queries[:3] if expanded_queries else [request.primary_role]
    modifiers: list[str] = []
    if request.location:
        modifiers.append(f'"{request.location}"')
    if request.work_mode != "any":
        modifiers.append(request.work_mode)
    if request.experience_level != "any":
        modifiers.append(request.experience_level)
    if request.employment_type != "any":
        modifiers.append(request.employment_type.replace("_", " "))

    mod_str = " ".join(modifiers)
    queries: list[str] = []
    for idx, term in enumerate(terms):
        if idx == 0:
            q = f'"{term}" {mod_str} {ATS_DOMAIN_CLAUSE}'.strip()
        else:
            q = f'"{term}" {mod_str} (careers OR jobs OR apply)'.strip()
        queries.append(" ".join(q.split()))
    return queries


def is_valid_job_posting(*, url: str, title: str, text: str) -> bool:
    """Validate that a Firecrawl result looks like a real job posting rather than noise."""
    if not url or not title:
        return False
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.lower()

    if any(bad in path for bad in NON_JOB_PATH_PATTERNS):
        return False
    if path in ("", "/"):
        return False

    lower_title = title.lower()
    if any(
        noise in lower_title
        for noise in ("top 10 ", "best ", "how to become", "salary guide", "course", "bootcamp")
    ):
        return False

    is_ats = any(h in host for h in ATS_HOST_HINTS) or any(
        seg in path for seg in ("/job/", "/jobs/", "/careers/", "/positions/", "/opening")
    )
    lower_text = (text or "").lower()
    signal_hits = sum(1 for kw in JOB_SIGNAL_KEYWORDS if kw in lower_text)

    if is_ats and (len(lower_text) >= 60 or signal_hits >= 1):
        return True
    return signal_hits >= 2 and len(lower_text) >= 120


def _infer_company_and_title(raw_title: str, url: str, markdown: str) -> tuple[str, str]:
    clean_title = " ".join((raw_title or "").split())
    company = ""

    # Common ATS title patterns: "Role at Company", "Company - Role", "Role | Company"
    if " at " in clean_title:
        parts = clean_title.rsplit(" at ", 1)
        clean_title, company = parts[0].strip(), parts[1].strip()
    elif " | " in clean_title:
        parts = [p.strip() for p in clean_title.split(" | ") if p.strip()]
        if len(parts) >= 2:
            clean_title = parts[0]
            company = parts[1]
    elif " - " in clean_title:
        parts = [p.strip() for p in clean_title.split(" - ") if p.strip()]
        if len(parts) >= 2:
            clean_title = parts[0]
            company = parts[1]

    # Remove trailing board suffixes
    for suffix in ("Greenhouse", "Lever", "Ashby", "Workday", "Careers", "Jobs"):
        if company.lower() == suffix.lower():
            company = ""

    if not company:
        parsed = urlparse(url)
        host = parsed.netloc.lower()
        path_parts = [p for p in parsed.path.split("/") if p]
        if any(h in host for h in ("greenhouse.io", "lever.co", "ashbyhq.com")) and path_parts:
            company = path_parts[0].replace("-", " ").title()
        elif host:
            domain_parts = [
                p
                for p in host.split(".")
                if p
                not in ("www", "jobs", "careers", "apply", "com", "io", "ai", "org", "co", "in")
            ]
            if domain_parts:
                company = domain_parts[0].replace("-", " ").title()

    if not company and markdown:
        m = re.search(r"(?:Company|Organization)\s*:\s*([^\n]+)", markdown, re.IGNORECASE)
        if m:
            company = m.group(1).strip()[:100]

    return clean_title[:255], company[:255]


def _extract_location_hint(text: str, fallback: str) -> str:
    if text:
        m = re.search(r"(?:Location|Based in|Office)\s*:\s*([^\n|]+)", text, re.IGNORECASE)
        if m:
            return m.group(1).strip()[:120]
    return fallback


class FirecrawlProvider:
    name = "firecrawl"

    @staticmethod
    async def search(
        request: DiscoverySearchRequest,
        expanded_queries: list[str],
    ) -> tuple[list[DiscoveredJobItem], ProviderExecutionReport]:
        settings = get_settings()
        started = time.perf_counter()

        if not settings.firecrawl_api_key.strip():
            return [], ProviderExecutionReport(
                provider="firecrawl",
                status="failed",
                result_count=0,
                queries_executed=[],
                duration_ms=int((time.perf_counter() - started) * 1000),
                error="FIRECRAWL_API_KEY is not configured on the backend.",
                metadata={"configured": False},
            )

        queries = build_firecrawl_search_queries(
            expanded_queries=expanded_queries,
            request=request,
        )
        base_url = settings.firecrawl_base_url.rstrip("/")
        if base_url.endswith("/v1"):
            base_url = f"{base_url[:-3]}/v2"
        headers = {
            "Authorization": f"Bearer {settings.firecrawl_api_key.strip()}",
            "Content-Type": "application/json",
        }
        per_query_limit = max(3, min(10, request.results_per_provider))
        timeout = httpx.Timeout(settings.discovery_timeout_seconds)

        raw_hits: list[dict[str, Any]] = []
        executed_queries: list[str] = []
        errors: list[str] = []

        async with httpx.AsyncClient(timeout=timeout) as client:

            async def _search_one(q: str) -> list[dict[str, Any]]:
                last_exc: Exception | None = None
                for attempt in range(2):
                    try:
                        resp = await client.post(
                            f"{base_url}/search",
                            headers=headers,
                            json={
                                "query": q,
                                "limit": per_query_limit,
                                "scrapeOptions": {"formats": ["markdown"]},
                            },
                        )
                        resp.raise_for_status()
                        payload = resp.json()
                        executed_queries.append(q)
                        data = payload.get("data", {})
                        if isinstance(data, dict):
                            web = data.get("web", [])
                            return web if isinstance(web, list) else []
                        return data if isinstance(data, list) else []
                    except Exception as exc:
                        last_exc = exc
                        if attempt == 0:
                            await asyncio.sleep(0.4)
                raise RuntimeError(f"Firecrawl search failed for '{q}': {last_exc}") from last_exc

            search_outcomes = await asyncio.gather(
                *[_search_one(q) for q in queries],
                return_exceptions=True,
            )
            for outcome in search_outcomes:
                if isinstance(outcome, Exception):
                    errors.append(str(outcome))
                else:
                    raw_hits.extend(outcome)

            # Deduplicate candidate URLs before optional scrape enrichment
            seen_urls: set[str] = set()
            unique_hits: list[dict[str, Any]] = []
            for hit in raw_hits:
                url = str(hit.get("url") or "").strip()
                canon = normalize_job_url(url)
                if not canon or canon in seen_urls:
                    continue
                seen_urls.add(canon)
                unique_hits.append(hit)

            # Scrape pages that returned thin descriptions (bounded to 5 scrapes per search)
            scrapes_remaining = 5
            items: list[DiscoveredJobItem] = []

            for hit in unique_hits:
                if len(items) >= request.results_per_provider:
                    break
                url = str(hit.get("url") or "").strip()
                raw_title = str(hit.get("title") or "").strip()
                markdown = str(hit.get("markdown") or hit.get("description") or "").strip()

                if len(markdown) < 180 and scrapes_remaining > 0 and url:
                    scrapes_remaining -= 1
                    try:
                        scrape_resp = await client.post(
                            f"{base_url}/scrape",
                            headers=headers,
                            json={"url": url, "formats": ["markdown"], "onlyMainContent": True},
                        )
                        if scrape_resp.status_code == 200:
                            scrape_data = scrape_resp.json().get("data", {})
                            scraped_md = str(scrape_data.get("markdown") or "").strip()
                            if len(scraped_md) > len(markdown):
                                markdown = scraped_md
                            if not raw_title:
                                raw_title = str(
                                    scrape_data.get("metadata", {}).get("title") or ""
                                ).strip()
                    except Exception:
                        pass

                if not is_valid_job_posting(url=url, title=raw_title, text=markdown):
                    continue

                title, company = _infer_company_and_title(raw_title, url, markdown)
                if not title:
                    continue
                location = _extract_location_hint(markdown, request.location)
                canon = normalize_job_url(url)
                host = urlparse(url).netloc.lower().removeprefix("www.")

                items.append(
                    DiscoveredJobItem(
                        fingerprint=compute_job_fingerprint(
                            canonical_url=canon,
                            company=company,
                            title=title,
                            location=location,
                        ),
                        external_job_id=canon,
                        title=title,
                        company=company,
                        location=location,
                        employment_type=""
                        if request.employment_type == "any"
                        else request.employment_type,
                        work_mode="" if request.work_mode == "any" else request.work_mode,
                        experience_level=""
                        if request.experience_level == "any"
                        else request.experience_level,
                        description=markdown[:8000],
                        source_url=url,
                        canonical_url=canon,
                        posted_at="",
                        providers=["firecrawl"],
                        source_labels=[f"Firecrawl ({host})" if host else "Firecrawl"],
                        provider_metadata={
                            "firecrawl": {
                                "host": host,
                                "url": url,
                                "raw_title": raw_title,
                            }
                        },
                    )
                )

        duration_ms = int((time.perf_counter() - started) * 1000)
        if not items and errors:
            return [], ProviderExecutionReport(
                provider="firecrawl",
                status="failed",
                result_count=0,
                queries_executed=executed_queries,
                duration_ms=duration_ms,
                error="; ".join(errors[:2]),
                metadata={"configured": True},
            )

        return items, ProviderExecutionReport(
            provider="firecrawl",
            status="success",
            result_count=len(items),
            queries_executed=executed_queries,
            duration_ms=duration_ms,
            error="; ".join(errors) if errors else None,
            metadata={"configured": True},
        )

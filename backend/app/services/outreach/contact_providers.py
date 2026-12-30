import re
from typing import Any

import httpx

from app.core.config import get_settings
from app.services.outreach.providers import (
    ContactDiscoveryProvider,
    DiscoveredContactCandidate,
)

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
LINKEDIN_PERSON_RE = re.compile(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_-]+/?")


class HunterContactProvider(ContactDiscoveryProvider):
    name = "hunter"

    def is_configured(self) -> bool:
        return bool(get_settings().hunter_api_key.strip())

    async def discover_contacts(
        self,
        *,
        company_name: str,
        domain: str = "",
        roles: list[str] | None = None,
        limit: int = 10,
    ) -> list[DiscoveredContactCandidate]:
        settings = get_settings()
        if not settings.hunter_api_key.strip() or not domain:
            return []
        params: dict[str, Any] = {
            "domain": domain,
            "api_key": settings.hunter_api_key.strip(),
            "limit": min(max(limit, 1), 20),
        }
        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            res = await client.get("https://api.hunter.io/v2/domain-search", params=params)
            res.raise_for_status()
            data = res.json().get("data") or {}

        results: list[DiscoveredContactCandidate] = []
        for item in data.get("emails") or []:
            first = (item.get("first_name") or "").strip()
            last = (item.get("last_name") or "").strip()
            full_name = f"{first} {last}".strip() or (item.get("value") or "").split("@")[0]
            if not full_name:
                continue
            designation = (item.get("position") or "").strip()
            if roles and designation and not any(r.lower() in designation.lower() for r in roles):
                continue
            sources = item.get("sources") or []
            src_url = sources[0].get("uri", "") if sources and isinstance(sources[0], dict) else ""
            results.append(
                DiscoveredContactCandidate(
                    full_name=full_name,
                    designation=designation,
                    company_name=company_name or (data.get("organization") or ""),
                    department=(item.get("department") or "").strip(),
                    linkedin_url=(item.get("linkedin") or "").strip(),
                    email=(item.get("value") or "").strip().lower(),
                    source_url=src_url,
                    provider=self.name,
                    confidence_score=min(1.0, float(item.get("confidence") or 0) / 100.0),
                    is_current_employee=True,
                    raw_metadata={"hunter_type": item.get("type", "")},
                )
            )
            if len(results) >= limit:
                break
        return results


class ApolloContactProvider(ContactDiscoveryProvider):
    name = "apollo"

    def is_configured(self) -> bool:
        return bool(get_settings().apollo_api_key.strip())

    async def discover_contacts(
        self,
        *,
        company_name: str,
        domain: str = "",
        roles: list[str] | None = None,
        limit: int = 10,
    ) -> list[DiscoveredContactCandidate]:
        settings = get_settings()
        if not settings.apollo_api_key.strip() or (not domain and not company_name):
            return []
        payload: dict[str, Any] = {
            "page": 1,
            "per_page": min(max(limit, 1), 25),
        }
        if domain:
            payload["q_organization_domains_list"] = [domain]
            payload["q_organization_domains"] = domain
        elif company_name:
            payload["q_organization_name"] = company_name
        if roles:
            payload["person_titles"] = roles

        headers = {
            "Content-Type": "application/json",
            "X-Api-Key": settings.apollo_api_key.strip(),
        }
        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            res = await client.post(
                "https://api.apollo.io/api/v1/mixed_people/api_search",
                json=payload,
                headers=headers,
            )
            res.raise_for_status()
            people = res.json().get("people") or []

        results: list[DiscoveredContactCandidate] = []
        for p in people[:limit]:
            full_name = (
                p.get("name")
                or f"{p.get('first_name') or ''} {p.get('last_name') or p.get('last_name_obfuscated') or ''}"
            ).strip()
            if not full_name:
                continue
            org = p.get("organization") or {}
            email_val = (p.get("email") or "").strip().lower()
            if "email_not_unlocked" in email_val:
                email_val = ""
            results.append(
                DiscoveredContactCandidate(
                    full_name=full_name,
                    designation=(p.get("title") or "").strip(),
                    company_name=(org.get("name") or company_name).strip(),
                    department=", ".join(p.get("departments") or [])[:120],
                    linkedin_url=(p.get("linkedin_url") or "").strip(),
                    email=email_val,
                    source_url=(p.get("linkedin_url") or "").strip(),
                    provider=self.name,
                    confidence_score=0.8 if email_val else 0.65,
                    is_current_employee=True,
                    raw_metadata={"apollo_id": p.get("id", "")},
                )
            )
        return results


class SnovContactProvider(ContactDiscoveryProvider):
    name = "snov"

    def is_configured(self) -> bool:
        s = get_settings()
        return bool(s.snov_client_id.strip() and s.snov_client_secret.strip())

    async def discover_contacts(
        self,
        *,
        company_name: str,
        domain: str = "",
        roles: list[str] | None = None,
        limit: int = 10,
    ) -> list[DiscoveredContactCandidate]:
        settings = get_settings()
        if not self.is_configured() or not domain:
            return []
        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            tok_res = await client.post(
                "https://api.snov.io/v1/oauth/access_token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": settings.snov_client_id.strip(),
                    "client_secret": settings.snov_client_secret.strip(),
                },
            )
            tok_res.raise_for_status()
            token = tok_res.json().get("access_token", "")
            if not token:
                return []
            res = await client.get(
                "https://api.snov.io/v2/domain-emails-with-info",
                params={"domain": domain, "type": "all", "limit": min(max(limit, 1), 20)},
                headers={"Authorization": f"Bearer {token}"},
            )
            res.raise_for_status()
            emails = res.json().get("emails") or []

        results: list[DiscoveredContactCandidate] = []
        for item in emails[:limit]:
            first = (item.get("firstName") or "").strip()
            last = (item.get("lastName") or "").strip()
            full_name = f"{first} {last}".strip()
            if not full_name:
                continue
            designation = (item.get("position") or "").strip()
            if roles and designation and not any(r.lower() in designation.lower() for r in roles):
                continue
            results.append(
                DiscoveredContactCandidate(
                    full_name=full_name,
                    designation=designation,
                    company_name=company_name,
                    linkedin_url=(item.get("sourcePage") or "").strip()
                    if "linkedin.com" in (item.get("sourcePage") or "")
                    else "",
                    email=(item.get("email") or "").strip().lower(),
                    source_url=(item.get("sourcePage") or "").strip(),
                    provider=self.name,
                    confidence_score=0.75 if item.get("status") == "verified" else 0.55,
                    is_current_employee=True,
                )
            )
        return results


class PublicTeamPageContactProvider(ContactDiscoveryProvider):
    name = "public_team_page"

    def is_configured(self) -> bool:
        return bool(get_settings().firecrawl_api_key.strip())

    @staticmethod
    async def fetch_public_snippets(
        *,
        company_name: str,
        domain: str = "",
        roles: list[str] | None = None,
    ) -> list[tuple[str, str]]:
        """Fetch public team/leadership/recruiter snippets via Firecrawl search + scrape."""
        settings = get_settings()
        if not settings.firecrawl_api_key.strip():
            return []

        base = settings.firecrawl_base_url.rstrip("/")
        headers = {
            "Authorization": f"Bearer {settings.firecrawl_api_key.strip()}",
            "Content-Type": "application/json",
        }
        snippets: list[tuple[str, str]] = []
        role_clause = (
            " OR ".join(f'"{r}"' for r in roles[:4])
            if roles
            else '"HR Manager" OR "Talent Acquisition" OR "Recruiter" OR "Engineering Manager" OR "CTO" OR "Founder"'
        )
        queries = []
        if company_name:
            queries.append(f'"{company_name}" ({role_clause})')
        if domain:
            queries.append(f"site:{domain} (team OR leadership OR about OR careers)")

        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            for q in queries[:2]:
                try:
                    res = await client.post(
                        f"{base}/search",
                        json={"query": q, "limit": 6},
                        headers=headers,
                    )
                    if res.status_code < 400:
                        for item in res.json().get("data") or []:
                            url = str(item.get("url") or "")
                            text = "\n".join(
                                str(item.get(k) or "")
                                for k in ("title", "description", "markdown")
                                if item.get(k)
                            ).strip()
                            if url and text:
                                snippets.append((url, text[:3500]))
                except Exception:
                    continue

            if domain:
                for path in ("/team", "/about", "/leadership", "/careers"):
                    url = f"https://{domain}{path}"
                    try:
                        res = await client.post(
                            f"{base}/scrape",
                            json={"url": url, "formats": ["markdown"]},
                            headers=headers,
                        )
                        if res.status_code >= 400:
                            continue
                        md = ((res.json().get("data") or {}).get("markdown") or "")[:6000]
                        if md.strip():
                            snippets.append((url, md))
                    except Exception:
                        continue
        return snippets

    async def discover_contacts(
        self,
        *,
        company_name: str,
        domain: str = "",
        roles: list[str] | None = None,
        limit: int = 10,
    ) -> list[DiscoveredContactCandidate]:
        snippets = await self.fetch_public_snippets(
            company_name=company_name, domain=domain, roles=roles
        )
        results: list[DiscoveredContactCandidate] = []
        seen_names: set[str] = set()

        for url, md in snippets:
            if len(results) >= limit:
                break
            for line in md.splitlines():
                cleaned = line.strip(" -*#•")
                if len(cleaned) < 6 or len(cleaned) > 140:
                    continue
                m = re.match(
                    r"^([A-Z][a-z]+(?:\s+[A-Z][a-z.'-]+){1,2})\s*[—–\-|,]\s*([A-Za-z0-9 /&]{3,60})$",
                    cleaned,
                )
                if not m:
                    continue
                name, role_txt = m.group(1).strip(), m.group(2).strip()
                if name.lower() in seen_names:
                    continue
                if roles and not any(r.lower() in role_txt.lower() for r in roles):
                    if not re.search(
                        r"\b(hr|recruit|talent|engineering|cto|founder|head|lead|manager)\b",
                        role_txt,
                        re.I,
                    ):
                        continue
                seen_names.add(name.lower())
                emails_in_line = EMAIL_RE.findall(cleaned)
                li_in_line = LINKEDIN_PERSON_RE.findall(cleaned)
                results.append(
                    DiscoveredContactCandidate(
                        full_name=name,
                        designation=role_txt,
                        company_name=company_name,
                        email=emails_in_line[0].lower() if emails_in_line else "",
                        linkedin_url=li_in_line[0] if li_in_line else "",
                        source_url=url,
                        provider=self.name,
                        confidence_score=0.65,
                        is_current_employee=True,
                    )
                )
                if len(results) >= limit:
                    break
        return results


def get_contact_providers() -> list[ContactDiscoveryProvider]:
    return [
        HunterContactProvider(),
        ApolloContactProvider(),
        SnovContactProvider(),
        PublicTeamPageContactProvider(),
    ]

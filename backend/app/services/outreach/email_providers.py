import re
from typing import Any

import httpx

from app.core.config import get_settings
from app.models.outreach import EmailDiscoveryStatus, EmailOrigin
from app.services.outreach.providers import (
    DiscoveredEmailCandidate,
    EmailFinderProvider,
    EmailVerificationProvider,
    VerificationCandidateResult,
)

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def _split_first_last(full_name: str) -> tuple[str, str]:
    parts = [p for p in (full_name or "").strip().split() if p]
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[-1]


class HunterEmailFinderProvider(EmailFinderProvider):
    name = "hunter"

    def is_configured(self) -> bool:
        return bool(get_settings().hunter_api_key.strip())

    async def find_email(
        self,
        *,
        full_name: str = "",
        domain: str = "",
        company_name: str = "",
    ) -> list[DiscoveredEmailCandidate]:
        settings = get_settings()
        if not self.is_configured() or not domain:
            return []
        first, last = _split_first_last(full_name)
        if not first or not last:
            return []
        params: dict[str, Any] = {
            "domain": domain,
            "first_name": first,
            "last_name": last,
            "api_key": settings.hunter_api_key.strip(),
        }
        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            res = await client.get("https://api.hunter.io/v2/email-finder", params=params)
            res.raise_for_status()
            data = res.json().get("data") or {}

        email_val = (data.get("email") or "").strip().lower()
        if not email_val:
            return []
        score = min(1.0, float(data.get("score") or 0) / 100.0)
        sources = data.get("sources") or []
        src_url = sources[0].get("uri", "") if sources and isinstance(sources[0], dict) else ""
        ver_status = ((data.get("verification") or {}).get("status") or "").lower()
        status = (
            EmailDiscoveryStatus.VERIFIED
            if ver_status == "valid"
            else EmailDiscoveryStatus.DISCOVERED
        )
        return [
            DiscoveredEmailCandidate(
                email=email_val,
                origin=EmailOrigin.PROVIDER,
                status=status,
                confidence_score=score,
                provider=self.name,
                source_url=src_url,
                raw_metadata={"verification_status": ver_status},
            )
        ]


class ProspeoEmailFinderProvider(EmailFinderProvider):
    name = "prospeo"

    def is_configured(self) -> bool:
        return bool(get_settings().prospeo_api_key.strip())

    async def find_email(
        self,
        *,
        full_name: str = "",
        domain: str = "",
        company_name: str = "",
    ) -> list[DiscoveredEmailCandidate]:
        settings = get_settings()
        if not self.is_configured() or not domain:
            return []
        first, last = _split_first_last(full_name)
        if not first or not last:
            return []
        headers = {
            "Content-Type": "application/json",
            "X-KEY": settings.prospeo_api_key.strip(),
        }
        payload = {"first_name": first, "last_name": last, "company": domain}
        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            res = await client.post(
                "https://api.prospeo.io/email-finder", json=payload, headers=headers
            )
            res.raise_for_status()
            resp = res.json().get("response") or {}
        email_val = (resp.get("email") or "").strip().lower()
        if not email_val:
            return []
        es = (resp.get("email_status") or "").upper()
        status = (
            EmailDiscoveryStatus.VERIFIED
            if es == "VALID"
            else EmailDiscoveryStatus.CATCH_ALL
            if es == "CATCH_ALL"
            else EmailDiscoveryStatus.DISCOVERED
        )
        return [
            DiscoveredEmailCandidate(
                email=email_val,
                origin=EmailOrigin.PROVIDER,
                status=status,
                confidence_score=0.85 if status == EmailDiscoveryStatus.VERIFIED else 0.65,
                provider=self.name,
                raw_metadata={"email_status": es},
            )
        ]


class PublicPageEmailExtractorProvider(EmailFinderProvider):
    name = "public_page_extractor"

    def is_configured(self) -> bool:
        return bool(get_settings().firecrawl_api_key.strip())

    async def find_email(
        self,
        *,
        full_name: str = "",
        domain: str = "",
        company_name: str = "",
    ) -> list[DiscoveredEmailCandidate]:
        settings = get_settings()
        if not self.is_configured() or not domain:
            return []
        base = settings.firecrawl_base_url.rstrip("/")
        headers = {
            "Authorization": f"Bearer {settings.firecrawl_api_key.strip()}",
            "Content-Type": "application/json",
        }
        found: list[DiscoveredEmailCandidate] = []
        seen: set[str] = set()
        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            for path in ("/contact", "/careers", "/about"):
                url = f"https://{domain}{path}"
                try:
                    res = await client.post(
                        f"{base}/scrape",
                        json={"url": url, "formats": ["markdown"]},
                        headers=headers,
                    )
                    if res.status_code >= 400:
                        continue
                    md = (res.json().get("data") or {}).get("markdown") or ""
                except Exception:
                    continue
                for em in EMAIL_RE.findall(md):
                    em_low = em.lower()
                    if em_low in seen or em_low.endswith((".png", ".jpg", ".svg")):
                        continue
                    seen.add(em_low)
                    found.append(
                        DiscoveredEmailCandidate(
                            email=em_low,
                            origin=EmailOrigin.PUBLIC_PAGE,
                            status=EmailDiscoveryStatus.DISCOVERED,
                            confidence_score=0.7,
                            provider=self.name,
                            source_url=url,
                        )
                    )
                    if len(found) >= 10:
                        return found
        return found


class HunterVerifierProvider(EmailVerificationProvider):
    name = "hunter"

    def is_configured(self) -> bool:
        return bool(get_settings().hunter_api_key.strip())

    async def verify_email(self, *, email: str) -> VerificationCandidateResult:
        settings = get_settings()
        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            res = await client.get(
                "https://api.hunter.io/v2/email-verifier",
                params={"email": email, "api_key": settings.hunter_api_key.strip()},
            )
            res.raise_for_status()
            data = res.json().get("data") or {}
        st = (data.get("status") or "").lower()
        mapped = {
            "valid": EmailDiscoveryStatus.VERIFIED,
            "invalid": EmailDiscoveryStatus.INVALID,
            "accept_all": EmailDiscoveryStatus.CATCH_ALL,
            "webmail": EmailDiscoveryStatus.RISKY,
            "disposable": EmailDiscoveryStatus.INVALID,
            "unknown": EmailDiscoveryStatus.UNKNOWN,
        }.get(st, EmailDiscoveryStatus.UNKNOWN)
        return VerificationCandidateResult(
            email=email.lower(),
            provider=self.name,
            result=mapped,
            confidence_score=min(1.0, float(data.get("score") or 0) / 100.0),
            metadata={
                "status": st,
                "regexp": data.get("regexp"),
                "smtp_check": data.get("smtp_check"),
            },
        )


class ZeroBounceVerifierProvider(EmailVerificationProvider):
    name = "zerobounce"

    def is_configured(self) -> bool:
        return bool(get_settings().zerobounce_api_key.strip())

    async def verify_email(self, *, email: str) -> VerificationCandidateResult:
        settings = get_settings()
        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            res = await client.get(
                "https://api.zerobounce.net/v2/validate",
                params={"api_key": settings.zerobounce_api_key.strip(), "email": email},
            )
            res.raise_for_status()
            data = res.json()
        st = (data.get("status") or "").lower()
        mapped = {
            "valid": EmailDiscoveryStatus.VERIFIED,
            "invalid": EmailDiscoveryStatus.INVALID,
            "catch-all": EmailDiscoveryStatus.CATCH_ALL,
            "spamtrap": EmailDiscoveryStatus.INVALID,
            "abuse": EmailDiscoveryStatus.RISKY,
            "do_not_mail": EmailDiscoveryStatus.RISKY,
            "unknown": EmailDiscoveryStatus.UNKNOWN,
        }.get(st, EmailDiscoveryStatus.UNKNOWN)
        return VerificationCandidateResult(
            email=email.lower(),
            provider=self.name,
            result=mapped,
            confidence_score=0.95 if mapped == EmailDiscoveryStatus.VERIFIED else 0.5,
            metadata={"status": st, "sub_status": data.get("sub_status", "")},
        )


class NeverBounceVerifierProvider(EmailVerificationProvider):
    name = "neverbounce"

    def is_configured(self) -> bool:
        return bool(get_settings().neverbounce_api_key.strip())

    async def verify_email(self, *, email: str) -> VerificationCandidateResult:
        settings = get_settings()
        async with httpx.AsyncClient(timeout=settings.outreach_provider_timeout_seconds) as client:
            res = await client.get(
                "https://api.neverbounce.com/v4/single/check",
                params={"key": settings.neverbounce_api_key.strip(), "email": email},
            )
            res.raise_for_status()
            data = res.json()
        st = (data.get("result") or "").lower()
        mapped = {
            "valid": EmailDiscoveryStatus.VERIFIED,
            "invalid": EmailDiscoveryStatus.INVALID,
            "catchall": EmailDiscoveryStatus.CATCH_ALL,
            "disposable": EmailDiscoveryStatus.INVALID,
            "unknown": EmailDiscoveryStatus.UNKNOWN,
        }.get(st, EmailDiscoveryStatus.UNKNOWN)
        return VerificationCandidateResult(
            email=email.lower(),
            provider=self.name,
            result=mapped,
            confidence_score=0.92 if mapped == EmailDiscoveryStatus.VERIFIED else 0.5,
            metadata={"result": st, "flags": data.get("flags", [])},
        )


def get_email_finder_providers() -> list[EmailFinderProvider]:
    return [
        HunterEmailFinderProvider(),
        ProspeoEmailFinderProvider(),
        PublicPageEmailExtractorProvider(),
    ]


def get_email_verification_providers() -> list[EmailVerificationProvider]:
    return [
        HunterVerifierProvider(),
        ZeroBounceVerifierProvider(),
        NeverBounceVerifierProvider(),
    ]

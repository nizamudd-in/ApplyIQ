from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from app.models.outreach import EmailDiscoveryStatus, EmailOrigin

PRIORITY_ROLE_KEYWORDS: tuple[tuple[int, tuple[str, ...]], ...] = (
    (1, ("hr manager", "human resources manager")),
    (2, ("talent acquisition", "talent partner")),
    (3, ("technical recruiter", "tech recruiter", "recruiter")),
    (4, ("recruitment manager", "recruiting manager", "head of talent")),
    (5, ("hr executive", "hr generalist", "people operations", "hrbp")),
    (6, ("engineering manager", "software manager", "eng manager")),
    (7, ("ai/ml team lead", "ml lead", "ai lead", "tech lead", "team lead")),
    (8, ("head of engineering", "vp of engineering", "director of engineering")),
    (9, ("cto", "chief technology officer")),
    (10, ("founder", "co-founder", "cofounder", "ceo")),
)


def get_role_priority_tier(designation: str) -> int:
    low = (designation or "").strip().lower()
    if not low:
        return 99
    for tier, keywords in PRIORITY_ROLE_KEYWORDS:
        if any(kw in low for kw in keywords):
            return tier
    return 50


@dataclass
class DiscoveredContactCandidate:
    full_name: str
    designation: str = ""
    company_name: str = ""
    department: str = ""
    linkedin_url: str = ""
    email: str = ""
    source_url: str = ""
    provider: str = ""
    confidence_score: float = 0.0
    is_current_employee: bool = True
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class DiscoveredEmailCandidate:
    email: str
    origin: EmailOrigin = EmailOrigin.PROVIDER
    status: EmailDiscoveryStatus = EmailDiscoveryStatus.DISCOVERED
    confidence_score: float = 0.0
    provider: str = ""
    source_url: str = ""
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class VerificationCandidateResult:
    email: str
    provider: str
    result: EmailDiscoveryStatus
    confidence_score: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


class ContactDiscoveryProvider(ABC):
    name: str = "base"

    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    async def discover_contacts(
        self,
        *,
        company_name: str,
        domain: str = "",
        roles: list[str] | None = None,
        limit: int = 10,
    ) -> list[DiscoveredContactCandidate]: ...


class EmailFinderProvider(ABC):
    name: str = "base"

    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    async def find_email(
        self,
        *,
        full_name: str = "",
        domain: str = "",
        company_name: str = "",
    ) -> list[DiscoveredEmailCandidate]: ...


class EmailVerificationProvider(ABC):
    name: str = "base"

    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    async def verify_email(self, *, email: str) -> VerificationCandidateResult: ...

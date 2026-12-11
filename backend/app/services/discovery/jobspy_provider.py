import asyncio
import math
import sys
import time
import types
from typing import Any

from app.core.config import get_settings
from app.schemas.discovery import (
    DiscoveredJobItem,
    DiscoverySearchRequest,
    ProviderExecutionReport,
)
from app.services.discovery.deduplication import compute_job_fingerprint
from app.services.job_service import normalize_job_url

SUPPORTED_JOBSPY_SITES = {"indeed", "linkedin", "zip_recruiter", "glassdoor", "google"}

EMPLOYMENT_TYPE_MAP: dict[str, str] = {
    "full_time": "fulltime",
    "part_time": "parttime",
    "contract": "contract",
    "internship": "internship",
}


def _safe_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float) and math.isnan(val):
        return ""
    text = str(val).strip()
    return "" if text.lower() == "nan" else text


def _ensure_jobspy_runtime_fallbacks() -> None:
    """Use real pandas/curl_cffi if available; fall back to pure-Python shims if DLL-blocked."""
    try:
        import pandas  # noqa: F401
    except (ImportError, AttributeError):

        class _FallbackDataFrame:
            def __init__(
                self, data: list[dict[str, Any]] | None = None, columns: list[str] | None = None
            ):
                self._rows: list[dict[str, Any]] = [dict(r) for r in (data or [])]
                self.columns = list(columns or (self._rows[0].keys() if self._rows else []))
                self.attrs: dict[str, Any] = {}

            @property
            def empty(self) -> bool:
                return len(self._rows) == 0

            def sort_values(
                self, by: list[str] | str, ascending: list[bool] | bool = True
            ) -> "_FallbackDataFrame":
                keys = [by] if isinstance(by, str) else list(by)
                asc = [ascending] * len(keys) if isinstance(ascending, bool) else list(ascending)
                rows = list(self._rows)
                for key, is_asc in reversed(list(zip(keys, asc, strict=False))):
                    rows.sort(key=lambda r: str(r.get(key) or ""), reverse=not is_asc)
                return _FallbackDataFrame(rows, columns=self.columns)

            def reset_index(self, drop: bool = True) -> "_FallbackDataFrame":
                _ = drop
                return self

            def astype(self, _types: dict[str, str]) -> "_FallbackDataFrame":
                return self

            def to_dict(self, orient: str = "records") -> list[dict[str, Any]]:
                _ = orient
                return list(self._rows)

        shim = types.ModuleType("pandas")
        shim.DataFrame = _FallbackDataFrame  # type: ignore[attr-defined]
        shim.isna = lambda x: x is None or (isinstance(x, float) and math.isnan(x))  # type: ignore[attr-defined]
        for mod_name in [k for k in sys.modules if k == "pandas" or k.startswith("pandas.")]:
            sys.modules.pop(mod_name, None)
        sys.modules["pandas"] = shim

    try:
        import curl_cffi  # noqa: F401
    except (ImportError, AttributeError):
        import requests as std_requests

        class _CurlSession(std_requests.Session):
            def __class_getitem__(cls, _item: Any) -> type["_CurlSession"]:
                return cls

            def __init__(self, *args: Any, **kwargs: Any) -> None:
                kwargs.pop("impersonate", None)
                super().__init__(*args, **kwargs)

            def request(self, *args: Any, **kwargs: Any) -> Any:
                kwargs.pop("impersonate", None)
                kwargs.pop("curl_options", None)
                return super().request(*args, **kwargs)

        curl_req_mod = types.ModuleType("curl_cffi.requests")
        curl_req_mod.Session = _CurlSession  # type: ignore[attr-defined]
        curl_req_mod.Response = std_requests.Response  # type: ignore[attr-defined]
        curl_req_mod.exceptions = std_requests.exceptions  # type: ignore[attr-defined]
        curl_req_mod.get = std_requests.get  # type: ignore[attr-defined]
        curl_req_mod.post = std_requests.post  # type: ignore[attr-defined]

        class _CurlOpt:
            SSL_ENABLE_ALPN = 0
            HTTP_VERSION = 0

        curl_mod = types.ModuleType("curl_cffi")
        curl_mod.CurlOpt = _CurlOpt  # type: ignore[attr-defined]
        curl_mod.requests = curl_req_mod  # type: ignore[attr-defined]
        for mod_name in [k for k in sys.modules if k == "curl_cffi" or k.startswith("curl_cffi.")]:
            sys.modules.pop(mod_name, None)
        sys.modules["curl_cffi"] = curl_mod
        sys.modules["curl_cffi.requests"] = curl_req_mod


def _call_jobspy_scrape(
    *,
    site_name: list[str],
    search_term: str,
    location: str,
    results_wanted: int,
    hours_old: int,
    is_remote: bool,
    job_type: str | None,
    offset: int,
) -> Any:
    _ensure_jobspy_runtime_fallbacks()
    from jobspy import scrape_jobs

    kwargs: dict[str, Any] = {
        "site_name": site_name,
        "search_term": search_term,
        "location": location or "Remote",
        "results_wanted": results_wanted,
        "hours_old": hours_old,
        "is_remote": is_remote,
        "offset": offset,
        "verbose": 0,
    }
    if job_type:
        kwargs["job_type"] = job_type
    return scrape_jobs(**kwargs)


class JobSpyProvider:
    name = "jobspy"

    @staticmethod
    async def search(
        request: DiscoverySearchRequest,
        expanded_queries: list[str],
    ) -> tuple[list[DiscoveredJobItem], ProviderExecutionReport]:
        settings = get_settings()
        started = time.perf_counter()

        sites = [
            s.strip().lower()
            for s in request.jobspy_sites
            if s.strip().lower() in SUPPORTED_JOBSPY_SITES
        ]
        if not sites:
            sites = ["indeed", "linkedin", "google"]

        # Cap concurrent query fan-out to avoid aggressive job-board rate limiting
        queries_to_run = expanded_queries[:3] if expanded_queries else [request.primary_role]
        per_query_limit = max(
            3, min(15, math.ceil(request.results_per_provider / len(queries_to_run)) + 2)
        )
        offset = (request.page - 1) * request.results_per_provider
        job_type = EMPLOYMENT_TYPE_MAP.get(request.employment_type)
        is_remote = request.work_mode == "remote"

        items: list[DiscoveredJobItem] = []
        errors: list[str] = []
        executed_queries: list[str] = []

        async def _run_single_query(term: str) -> list[DiscoveredJobItem]:
            last_exc: Exception | None = None
            for attempt in range(2):
                try:
                    df = await asyncio.wait_for(
                        asyncio.to_thread(
                            _call_jobspy_scrape,
                            site_name=sites,
                            search_term=term,
                            location=request.location,
                            results_wanted=per_query_limit,
                            hours_old=request.hours_old,
                            is_remote=is_remote,
                            job_type=job_type,
                            offset=offset,
                        ),
                        timeout=settings.discovery_timeout_seconds,
                    )
                    executed_queries.append(term)
                    return JobSpyProvider._normalize_dataframe(df, query_used=term, request=request)
                except Exception as exc:
                    last_exc = exc
                    if attempt == 0:
                        await asyncio.sleep(0.4)
            raise RuntimeError(f"Query '{term}' failed: {last_exc}") from last_exc

        query_results = await asyncio.gather(
            *[_run_single_query(term) for term in queries_to_run],
            return_exceptions=True,
        )

        for res in query_results:
            if isinstance(res, Exception):
                errors.append(str(res))
            else:
                items.extend(res)

        # Cap to requested results_per_provider
        items = items[: request.results_per_provider]
        duration_ms = int((time.perf_counter() - started) * 1000)

        if not items and errors:
            return [], ProviderExecutionReport(
                provider="jobspy",
                status="failed",
                result_count=0,
                queries_executed=executed_queries,
                duration_ms=duration_ms,
                error="; ".join(errors[:2]),
                metadata={"sites": sites, "page": request.page},
            )

        return items, ProviderExecutionReport(
            provider="jobspy",
            status="success",
            result_count=len(items),
            queries_executed=executed_queries,
            duration_ms=duration_ms,
            error="; ".join(errors) if errors else None,
            metadata={"sites": sites, "page": request.page},
        )

    @staticmethod
    def _normalize_dataframe(
        df: Any, *, query_used: str, request: DiscoverySearchRequest
    ) -> list[DiscoveredJobItem]:
        if df is None or getattr(df, "empty", True):
            return []

        records = df.to_dict(orient="records")
        normalized: list[DiscoveredJobItem] = []

        for row in records:
            title = _safe_str(row.get("title"))
            if not title:
                continue
            company = _safe_str(row.get("company"))
            location = _safe_str(row.get("location"))
            site = _safe_str(row.get("site")) or "jobspy"
            job_url = _safe_str(row.get("job_url"))
            direct_url = _safe_str(row.get("job_url_direct"))
            source_url = direct_url or job_url
            canonical = normalize_job_url(source_url)
            description = _safe_str(row.get("description"))
            external_id = _safe_str(row.get("id"))
            job_type = _safe_str(row.get("job_type")) or (
                "" if request.employment_type == "any" else request.employment_type
            )
            is_remote_row = row.get("is_remote")
            work_mode = (
                "remote"
                if is_remote_row is True
                else ("" if request.work_mode == "any" else request.work_mode)
            )
            posted_at = _safe_str(row.get("date_posted"))

            min_amt = _safe_str(row.get("min_amount"))
            max_amt = _safe_str(row.get("max_amount"))
            currency = _safe_str(row.get("currency"))
            salary = f"{currency} {min_amt}-{max_amt}".strip() if (min_amt or max_amt) else ""

            normalized.append(
                DiscoveredJobItem(
                    fingerprint=compute_job_fingerprint(
                        canonical_url=canonical,
                        company=company,
                        title=title,
                        location=location,
                    ),
                    external_job_id=external_id,
                    title=title,
                    company=company,
                    location=location,
                    employment_type=job_type,
                    work_mode=work_mode,
                    experience_level=""
                    if request.experience_level == "any"
                    else request.experience_level,
                    description=description,
                    source_url=source_url,
                    canonical_url=canonical,
                    posted_at=posted_at,
                    providers=["jobspy"],
                    source_labels=[f"JobSpy ({site.title()})"],
                    provider_metadata={
                        "jobspy": {
                            "site": site,
                            "job_url": job_url,
                            "job_url_direct": direct_url,
                            "external_id": external_id,
                            "salary": salary,
                            "query_used": query_used,
                        }
                    },
                )
            )
        return normalized

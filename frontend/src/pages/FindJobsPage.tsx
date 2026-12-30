import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  BookmarkPlus,
  CheckCircle2,
  Compass,
  ExternalLink,
  FilePenLine,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  X,
  AlertTriangle,
} from "lucide-react";
import {
  api,
  type DiscoveredJobItem,
  type DiscoveryProviderName,
  type EmploymentType,
  type ExperienceLevel,
  type PersistedJobHistoryItem,
  type ProviderExecutionReport,
  type WorkMode,
} from "@/api/client";

type ProviderFilter = "all" | "jobspy" | "firecrawl";
type LifecycleTab = "all" | "searched" | "saved" | "applied" | "interview" | "archived";

type EnrichedJobItem = DiscoveredJobItem & {
  lifecycle_status: string;
  searched_at?: string;
  applied_at?: string | null;
  application_id?: string | null;
};

function getLifecycleBucket(status: string): LifecycleTab {
  const s = (status || "SEARCHED").toUpperCase();
  if (s === "SEARCHED") return "searched";
  if (s === "SAVED" || s === "PREPARING") return "saved";
  if (s === "APPLIED" || s === "ASSESSMENT") return "applied";
  if (s === "INTERVIEW" || s === "OFFER") return "interview";
  return "archived";
}

function formatJobDate(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

function normalizeKey(value: string): string {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export function mergeDiscoveredJobsClient(
  lists: DiscoveredJobItem[][]
): { jobs: DiscoveredJobItem[]; duplicatesRemoved: number } {
  const merged: DiscoveredJobItem[] = [];
  const byUrl = new Map<string, number>();
  const byCtl = new Map<string, number>();
  let duplicatesRemoved = 0;

  for (const list of lists) {
    for (const item of list) {
      const canon = item.canonical_url || item.source_url;
      const companyNorm = normalizeKey(item.company);
      const titleNorm = normalizeKey(item.title);
      const locNorm = normalizeKey(item.location);
      const ctlKey =
        companyNorm && titleNorm ? `${companyNorm}|${titleNorm}|${locNorm}` : "";

      let existingIdx: number | undefined;
      if (canon && byUrl.has(canon)) {
        existingIdx = byUrl.get(canon);
      } else if (ctlKey && byCtl.has(ctlKey)) {
        existingIdx = byCtl.get(ctlKey);
      }

      if (existingIdx === undefined) {
        const idx = merged.length;
        merged.push({
          ...item,
          providers: [...item.providers],
          source_labels: [...item.source_labels],
          provider_metadata: { ...item.provider_metadata },
        });
        if (canon) byUrl.set(canon, idx);
        if (ctlKey) byCtl.set(ctlKey, idx);
        continue;
      }

      duplicatesRemoved += 1;
      const existing = merged[existingIdx];
      for (const p of item.providers) {
        if (!existing.providers.includes(p)) existing.providers.push(p);
      }
      for (const lbl of item.source_labels) {
        if (lbl && !existing.source_labels.includes(lbl)) {
          existing.source_labels.push(lbl);
        }
      }
      existing.provider_metadata = {
        ...item.provider_metadata,
        ...existing.provider_metadata,
      };
      if (item.description.length > existing.description.length) {
        existing.description = item.description;
      }
    }
  }

  return { jobs: merged, duplicatesRemoved };
}

export function FindJobsPage() {
  const navigate = useNavigate();

  const [primaryRole, setPrimaryRole] = useState("AI Engineer");
  const [location, setLocation] = useState("");
  const [experienceLevel, setExperienceLevel] = useState<ExperienceLevel>("any");
  const [employmentType, setEmploymentType] = useState<EmploymentType>("any");
  const [workMode, setWorkMode] = useState<WorkMode>("any");
  const [excludedTerms, setExcludedTerms] = useState<string[]>([]);
  const [customTerms, setCustomTerms] = useState<string[]>([]);
  const [newCustomTerm, setNewCustomTerm] = useState("");
  const [enabledProviders, setEnabledProviders] = useState<DiscoveryProviderName[]>([
    "jobspy",
    "firecrawl",
  ]);
  const [generatedTerms, setGeneratedTerms] = useState<string[]>([]);
  const [activeTerms, setActiveTerms] = useState<string[]>([]);

  const [prefsLoaded, setPrefsLoaded] = useState(false);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [prefsMessage, setPrefsMessage] = useState("");

  // Independent provider state
  const [loadingByProvider, setLoadingByProvider] = useState<
    Record<DiscoveryProviderName, boolean>
  >({ jobspy: false, firecrawl: false });
  const [resultsByProvider, setResultsByProvider] = useState<
    Record<DiscoveryProviderName, DiscoveredJobItem[]>
  >({ jobspy: [], firecrawl: [] });
  const [reportsByProvider, setReportsByProvider] = useState<
    Partial<Record<DiscoveryProviderName, ProviderExecutionReport>>
  >({});

  const [activeFilter, setActiveFilter] = useState<ProviderFilter>("all");
  const [lifecycleTab, setLifecycleTab] = useState<LifecycleTab>("all");
  const [historyJobs, setHistoryJobs] = useState<PersistedJobHistoryItem[]>([]);
  const [savingJobKey, setSavingJobKey] = useState<string | null>(null);
  const [markingAppliedKey, setMarkingAppliedKey] = useState<string | null>(null);
  const [savedJobIds, setSavedJobIds] = useState<Record<string, string>>({});

  async function refreshHistory() {
    try {
      const hist = await api.getDiscoveryHistory?.();
      if (hist?.jobs) setHistoryJobs(hist.jobs);
    } catch {
      // ignore if history unavailable
    }
  }

  useEffect(() => {
    let cancelled = false;
    api
      .getDiscoveryPreferences()
      .then((pref) => {
        if (cancelled) return;
        if (pref.primary_role) setPrimaryRole(pref.primary_role);
        setLocation(pref.location || "");
        setExperienceLevel(pref.experience_level || "any");
        setEmploymentType(pref.employment_type || "any");
        setWorkMode(pref.work_mode || "any");
        setExcludedTerms(pref.excluded_terms || []);
        setCustomTerms(pref.custom_terms || []);
        if (pref.enabled_providers?.length) {
          setEnabledProviders(pref.enabled_providers);
        }
        setPrefsLoaded(true);
      })
      .catch(() => {
        if (!cancelled) setPrefsLoaded(true);
      });

    api
      .getLatestDiscoveryResults?.()
      .then((latest) => {
        if (cancelled || !latest?.jobs?.length) return;
        const byProv: Record<DiscoveryProviderName, DiscoveredJobItem[]> = {
          jobspy: [],
          firecrawl: [],
        };
        const savedMap: Record<string, string> = {};
        for (const j of latest.jobs) {
          if (j.providers.includes("jobspy")) byProv.jobspy.push(j);
          if (j.providers.includes("firecrawl")) byProv.firecrawl.push(j);
          if (j.saved_job_id) savedMap[j.fingerprint] = j.saved_job_id;
        }
        setResultsByProvider(byProv);
        if (latest.provider_reports) setReportsByProvider(latest.provider_reports);
        if (Object.keys(savedMap).length > 0) {
          setSavedJobIds((prev) => ({ ...savedMap, ...prev }));
        }
      })
      .catch(() => {
        // ignore if no saved results yet
      });

    api
      .getDiscoveryHistory?.()
      ?.then((hist) => {
        if (!cancelled && hist?.jobs) setHistoryJobs(hist.jobs);
      })
      ?.catch(() => {
        // ignore if history unavailable
      });

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!prefsLoaded || !primaryRole.trim()) return;
    const timer = setTimeout(() => {
      api
        .expandDiscoveryQueries({
          primary_role: primaryRole,
          experience_level: experienceLevel,
          employment_type: employmentType,
          work_mode: workMode,
          excluded_terms: excludedTerms,
          custom_terms: customTerms,
        })
        .then((res) => {
          setGeneratedTerms(res.generated_terms);
          setActiveTerms(res.active_terms);
        })
        .catch(() => {
          // ignore preview error
        });
    }, 200);
    return () => clearTimeout(timer);
  }, [
    prefsLoaded,
    primaryRole,
    experienceLevel,
    employmentType,
    workMode,
    excludedTerms,
    customTerms,
  ]);

  function toggleProvider(prov: DiscoveryProviderName) {
    setEnabledProviders((prev) =>
      prev.includes(prov) ? prev.filter((p) => p !== prov) : [...prev, prov]
    );
  }

  function handleExcludeTerm(term: string) {
    setExcludedTerms((prev) => (prev.includes(term) ? prev : [...prev, term]));
    setCustomTerms((prev) => prev.filter((t) => t.toLowerCase() !== term.toLowerCase()));
  }

  function handleAddCustomTerm() {
    const clean = newCustomTerm.trim();
    if (!clean) return;
    setExcludedTerms((prev) => prev.filter((t) => t.toLowerCase() !== clean.toLowerCase()));
    setCustomTerms((prev) =>
      prev.some((t) => t.toLowerCase() === clean.toLowerCase()) ? prev : [...prev, clean]
    );
    setNewCustomTerm("");
  }

  async function handleSavePreferences() {
    if (!primaryRole.trim()) return;
    setSavingPrefs(true);
    setPrefsMessage("");
    try {
      await api.updateDiscoveryPreferences({
        primary_role: primaryRole.trim(),
        location: location.trim(),
        experience_level: experienceLevel,
        employment_type: employmentType,
        work_mode: workMode,
        excluded_terms: excludedTerms,
        custom_terms: customTerms,
        enabled_providers: enabledProviders,
        jobspy_sites: ["indeed", "linkedin", "google"],
        results_per_provider: 15,
      });
      setPrefsMessage("Search preferences saved.");
    } catch (err) {
      setPrefsMessage(err instanceof Error ? err.message : "Failed to save preferences.");
    } finally {
      setSavingPrefs(false);
    }
  }

  async function runSearch(forceRefresh = false) {
    if (!primaryRole.trim() || enabledProviders.length === 0) return;

    const basePayload = {
      primary_role: primaryRole.trim(),
      location: location.trim(),
      experience_level: experienceLevel,
      employment_type: employmentType,
      work_mode: workMode,
      excluded_terms: excludedTerms,
      custom_terms: customTerms,
      jobspy_sites: ["indeed", "linkedin", "google"],
      results_per_provider: 15,
      force_refresh: forceRefresh,
      hours_old: 168,
      page: 1,
    };

    // Save preferences once before launching concurrent provider searches
    try {
      await api.updateDiscoveryPreferences({
        ...basePayload,
        enabled_providers: enabledProviders,
      });
    } catch {
      // non-fatal
    }

    const nextLoading: Record<DiscoveryProviderName, boolean> = {
      jobspy: enabledProviders.includes("jobspy"),
      firecrawl: enabledProviders.includes("firecrawl"),
    };
    setLoadingByProvider(nextLoading);
    setResultsByProvider({ jobspy: [], firecrawl: [] });
    setReportsByProvider({});

    await Promise.allSettled(
      enabledProviders.map(async (prov) => {
        try {
          const res = await api.searchDiscoveryJobs({
            ...basePayload,
            enabled_providers: [prov],
            save_preferences: false,
          });
          setResultsByProvider((prev) => ({ ...prev, [prov]: res.jobs }));
          const autoSaved: Record<string, string> = {};
          for (const j of res.jobs) {
            if (j.saved_job_id) autoSaved[j.fingerprint] = j.saved_job_id;
          }
          if (Object.keys(autoSaved).length > 0) {
            setSavedJobIds((prev) => ({ ...prev, ...autoSaved }));
          }
          const report = res.provider_reports[prov];
          if (report) {
            setReportsByProvider((prev) => ({ ...prev, [prov]: report }));
          }
        } catch (err) {
          setReportsByProvider((prev) => ({
            ...prev,
            [prov]: {
              provider: prov,
              status: "failed",
              result_count: 0,
              queries_executed: [],
              cached: false,
              duration_ms: 0,
              error: err instanceof Error ? err.message : `${prov} search failed`,
              metadata: {},
            },
          }));
        } finally {
          setLoadingByProvider((prev) => ({ ...prev, [prov]: false }));
        }
      })
    );
    await refreshHistory();
  }

  const { jobs: unifiedJobs, duplicatesRemoved } = useMemo(
    () => mergeDiscoveredJobsClient([resultsByProvider.jobspy, resultsByProvider.firecrawl]),
    [resultsByProvider]
  );

  const allDisplayJobs: EnrichedJobItem[] = useMemo(() => {
    const byJobId = new Map<string, PersistedJobHistoryItem>();
    const byUrl = new Map<string, PersistedJobHistoryItem>();
    for (const h of historyJobs) {
      byJobId.set(h.job_id, h);
      if (h.source_url) byUrl.set(h.source_url.toLowerCase(), h);
    }

    const seenJobIds = new Set<string>();
    const seenUrls = new Set<string>();
    const out: EnrichedJobItem[] = [];

    for (const j of unifiedJobs) {
      const sid = savedJobIds[j.fingerprint] || j.saved_job_id || "";
      const urlKey = (j.canonical_url || j.source_url || "").toLowerCase();
      const hist = (sid ? byJobId.get(sid) : undefined) || (urlKey ? byUrl.get(urlKey) : undefined);
      if (hist) seenJobIds.add(hist.job_id);
      if (urlKey) seenUrls.add(urlKey);
      out.push({
        ...j,
        saved_job_id: sid || hist?.job_id || j.saved_job_id,
        lifecycle_status: hist?.lifecycle_status || "SEARCHED",
        searched_at: hist?.searched_at || j.posted_at || undefined,
        applied_at: hist?.applied_at ?? null,
        application_id: hist?.application_id ?? null,
      });
    }

    for (const h of historyJobs) {
      const urlKey = (h.source_url || "").toLowerCase();
      if (seenJobIds.has(h.job_id) || (urlKey && seenUrls.has(urlKey))) continue;
      const provs: DiscoveryProviderName[] = [];
      if (h.extraction_source.includes("jobspy")) provs.push("jobspy");
      if (h.extraction_source.includes("firecrawl")) provs.push("firecrawl");
      out.push({
        fingerprint: `hist-${h.job_id}`,
        external_job_id: h.job_id,
        title: h.title,
        company: h.company,
        location: h.location,
        employment_type: h.employment_type,
        work_mode: "",
        experience_level: "",
        description: h.description,
        source_url: h.source_url,
        canonical_url: h.source_url,
        posted_at: "",
        providers: provs,
        source_labels: h.extraction_source ? [h.extraction_source] : ["Saved History"],
        provider_metadata: {},
        saved_job_id: h.job_id,
        lifecycle_status: h.lifecycle_status,
        searched_at: h.searched_at,
        applied_at: h.applied_at,
        application_id: h.application_id,
      });
    }

    return out;
  }, [unifiedJobs, historyJobs, savedJobIds]);

  const tabCounts = useMemo(() => {
    const counts: Record<LifecycleTab, number> = {
      all: allDisplayJobs.length,
      searched: 0,
      saved: 0,
      applied: 0,
      interview: 0,
      archived: 0,
    };
    for (const j of allDisplayJobs) {
      counts[getLifecycleBucket(j.lifecycle_status)] += 1;
    }
    return counts;
  }, [allDisplayJobs]);

  const filteredJobs = useMemo(() => {
    return allDisplayJobs.filter((j) => {
      if (lifecycleTab !== "all" && getLifecycleBucket(j.lifecycle_status) !== lifecycleTab) {
        return false;
      }
      if (activeFilter !== "all" && !j.providers.includes(activeFilter)) {
        return false;
      }
      return true;
    });
  }, [allDisplayJobs, lifecycleTab, activeFilter]);

  const jobspyCount = useMemo(
    () => allDisplayJobs.filter((j) => j.providers.includes("jobspy")).length,
    [allDisplayJobs]
  );
  const firecrawlCount = useMemo(
    () => allDisplayJobs.filter((j) => j.providers.includes("firecrawl")).length,
    [allDisplayJobs]
  );

  async function handleMarkApplied(job: EnrichedJobItem) {
    setMarkingAppliedKey(job.fingerprint);
    try {
      let jobId = savedJobIds[job.fingerprint] || job.saved_job_id || "";
      if (!jobId) {
        const saved = await api.saveDiscoveredJob({
          title: job.title,
          company: job.company,
          location: job.location,
          employment_type: job.employment_type,
          description: job.description,
          source_url: job.source_url,
          providers: job.providers,
        });
        jobId = saved.id;
        setSavedJobIds((prev) => ({ ...prev, [job.fingerprint]: jobId }));
      }
      if (job.application_id) {
        await api.updateApplication(job.application_id, { status: "APPLIED" });
      } else {
        await api.createApplication({
          job_id: jobId,
          status: "APPLIED",
        });
      }
      await refreshHistory();
    } finally {
      setMarkingAppliedKey(null);
    }
  }

  async function handleSaveJob(job: DiscoveredJobItem, thenNavigate?: "/resume-studio" | "/job-analyzer") {
    setSavingJobKey(job.fingerprint);
    try {
      const saved = await api.saveDiscoveredJob({
        title: job.title,
        company: job.company,
        location: job.location,
        employment_type: job.employment_type,
        description: job.description,
        source_url: job.source_url,
        providers: job.providers,
      });
      setSavedJobIds((prev) => ({ ...prev, [job.fingerprint]: saved.id }));
      if (thenNavigate) {
        navigate(thenNavigate);
      }
    } finally {
      setSavingJobKey(null);
    }
  }

  const anyLoading = loadingByProvider.jobspy || loadingByProvider.firecrawl;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#2C1E16] flex items-center gap-2">
            <Compass className="h-5 w-5 text-[#2C1E16]" />
            Find Jobs (JobSpy + Firecrawl)
          </h1>
          <p className="text-sm text-[#5C4D44] mt-1">
            Enter one role and your preferences. JobSpy and Firecrawl search independently in
            parallel using automatically expanded job titles.
          </p>
        </div>
        <button
          type="button"
          onClick={handleSavePreferences}
          disabled={savingPrefs || !primaryRole.trim()}
          className="px-3 py-1.5 rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] hover:bg-[#F3ECE4] text-xs font-medium text-[#2C1E16] disabled:opacity-50"
        >
          {savingPrefs ? "Saving..." : "Save Preferences"}
        </button>
      </div>

      {prefsMessage && (
        <div className="text-xs text-[#2C1E16] bg-[#2C1E16] text-[#FBF9F6]/10 border border-sky-500/30 rounded-2xl px-3 py-2">
          {prefsMessage}
        </div>
      )}

      {/* Search Configuration */}
      <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-4 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-3">
          <label className="block space-y-1 lg:col-span-2">
            <span className="text-xs font-medium text-[#5C4D44]">Primary Job Role</span>
            <input
              type="text"
              value={primaryRole}
              onChange={(e) => setPrimaryRole(e.target.value)}
              placeholder="e.g. AI Engineer"
              className="w-full rounded-2xl border border-[#E6DDD3] bg-zinc-950 px-3 py-2 text-sm text-[#2C1E16] focus:border-[#2C1E16] focus:outline-none focus:ring-2 focus:ring-[#2C1E16]/15 focus:outline-none"
            />
          </label>

          <label className="block space-y-1">
            <span className="text-xs font-medium text-[#5C4D44]">Location</span>
            <input
              type="text"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="e.g. Hyderabad or Remote"
              className="w-full rounded-2xl border border-[#E6DDD3] bg-zinc-950 px-3 py-2 text-sm text-[#2C1E16] focus:border-[#2C1E16] focus:outline-none focus:ring-2 focus:ring-[#2C1E16]/15 focus:outline-none"
            />
          </label>

          <label className="block space-y-1">
            <span className="text-xs font-medium text-[#5C4D44]">Experience Level</span>
            <select
              value={experienceLevel}
              onChange={(e) => setExperienceLevel(e.target.value as ExperienceLevel)}
              className="w-full rounded-2xl border border-[#E6DDD3] bg-zinc-950 px-3 py-2 text-sm text-[#2C1E16] focus:border-[#2C1E16] focus:outline-none focus:ring-2 focus:ring-[#2C1E16]/15 focus:outline-none"
            >
              <option value="any">Any Level</option>
              <option value="internship">Internship</option>
              <option value="entry">Entry / Junior</option>
              <option value="mid">Mid-Level</option>
              <option value="senior">Senior</option>
            </select>
          </label>

          <div className="grid grid-cols-2 gap-2">
            <label className="block space-y-1">
              <span className="text-xs font-medium text-[#5C4D44]">Type</span>
              <select
                value={employmentType}
                onChange={(e) => setEmploymentType(e.target.value as EmploymentType)}
                className="w-full rounded-2xl border border-[#E6DDD3] bg-zinc-950 px-2.5 py-2 text-sm text-[#2C1E16] focus:border-[#2C1E16] focus:outline-none focus:ring-2 focus:ring-[#2C1E16]/15 focus:outline-none"
              >
                <option value="any">Any</option>
                <option value="full_time">Full-time</option>
                <option value="internship">Internship</option>
                <option value="contract">Contract</option>
                <option value="part_time">Part-time</option>
              </select>
            </label>

            <label className="block space-y-1">
              <span className="text-xs font-medium text-[#5C4D44]">Work Mode</span>
              <select
                value={workMode}
                onChange={(e) => setWorkMode(e.target.value as WorkMode)}
                className="w-full rounded-2xl border border-[#E6DDD3] bg-zinc-950 px-2.5 py-2 text-sm text-[#2C1E16] focus:border-[#2C1E16] focus:outline-none focus:ring-2 focus:ring-[#2C1E16]/15 focus:outline-none"
              >
                <option value="any">Any</option>
                <option value="remote">Remote</option>
                <option value="hybrid">Hybrid</option>
                <option value="onsite">Onsite</option>
              </select>
            </label>
          </div>
        </div>

        {/* Automatic Query Expansion */}
        <div className="border-t border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] pt-3 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium text-[#5C4D44]">
              Automatic Query Expansion ({activeTerms.length} active)
            </span>
            {excludedTerms.length > 0 && (
              <button
                type="button"
                onClick={() => setExcludedTerms([])}
                className="text-xs text-[#2C1E16] hover:underline"
              >
                Reset {excludedTerms.length} excluded
              </button>
            )}
          </div>
          <div className="flex flex-wrap gap-1.5">
            {activeTerms.map((term) => (
              <span
                key={term}
                className="inline-flex items-center gap-1 rounded-2xl bg-[#F3ECE4] border border-[#E6DDD3] px-2.5 py-1 text-xs text-[#2C1E16]"
              >
                {term}
                <button
                  type="button"
                  aria-label={`Exclude ${term}`}
                  onClick={() => handleExcludeTerm(term)}
                  className="text-[#5C4D44] hover:text-rose-400"
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            ))}
            {generatedTerms.length === 0 && (
              <span className="text-xs text-[#5C4D44]">Enter a role to generate variations.</span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-1">
            <input
              type="text"
              value={newCustomTerm}
              onChange={(e) => setNewCustomTerm(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  handleAddCustomTerm();
                }
              }}
              placeholder="Optional: add custom variation"
              className="rounded-2xl border border-[#E6DDD3] bg-zinc-950 px-2.5 py-1 text-xs text-[#2C1E16] focus:border-[#2C1E16] focus:outline-none focus:ring-2 focus:ring-[#2C1E16]/15 focus:outline-none w-56"
            />
            <button
              type="button"
              onClick={handleAddCustomTerm}
              className="inline-flex items-center gap-1 rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] px-2.5 py-1 text-xs text-[#2C1E16] hover:bg-[#F3ECE4]"
            >
              <Plus className="h-3 w-3" /> Add Term
            </button>
          </div>
        </div>

        {/* Providers & Search CTA */}
        <div className="border-t border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] pt-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-4 text-xs text-[#5C4D44]">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={enabledProviders.includes("jobspy")}
                onChange={() => toggleProvider("jobspy")}
                className="rounded border-zinc-600 bg-[#FAF7F2]"
              />
              <span>JobSpy (Job Boards)</span>
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={enabledProviders.includes("firecrawl")}
                onChange={() => toggleProvider("firecrawl")}
                className="rounded border-zinc-600 bg-[#FAF7F2]"
              />
              <span>Firecrawl (Career Pages &amp; ATS)</span>
            </label>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => runSearch(true)}
              disabled={anyLoading || !primaryRole.trim() || enabledProviders.length === 0}
              className="inline-flex items-center gap-1.5 rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] px-3 py-2 text-xs font-medium text-[#2C1E16] hover:bg-[#F3ECE4] disabled:opacity-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Fresh Search
            </button>
            <button
              type="button"
              onClick={() => runSearch(false)}
              disabled={anyLoading || !primaryRole.trim() || enabledProviders.length === 0}
              className="inline-flex items-center gap-2 rounded-2xl bg-[#2C1E16] text-[#FBF9F6] hover:bg-[#F3ECE4] hover:text-[#2C1E16] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              {anyLoading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Search className="h-4 w-4" />
              )}
              Search Jobs
            </button>
          </div>
        </div>
      </div>

      {/* Independent Provider Execution Status */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {(["jobspy", "firecrawl"] as DiscoveryProviderName[]).map((prov) => {
          const isLoading = loadingByProvider[prov];
          const report = reportsByProvider[prov];
          const count = resultsByProvider[prov].length;
          return (
            <div
              key={prov}
              data-testid={`provider-status-${prov}`}
              className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] px-4 py-3 flex items-start justify-between gap-3"
            >
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-[#2C1E16] uppercase">{prov}</span>
                  {isLoading && (
                    <span className="inline-flex items-center gap-1 text-xs text-[#2C1E16]">
                      <Loader2 className="h-3 w-3 animate-spin" /> Searching...
                    </span>
                  )}
                  {!isLoading && report?.status === "success" && (
                    <span className="text-xs text-[#2C1E16]">
                      {count} found ({report.duration_ms}ms)
                    </span>
                  )}
                  {!isLoading && report?.status === "cached" && (
                    <span className="text-xs text-[#2C1E16]">{count} cached</span>
                  )}
                  {!isLoading && report?.status === "failed" && (
                    <span className="inline-flex items-center gap-1 text-xs text-[#2C1E16]">
                      <AlertTriangle className="h-3 w-3" /> Failed
                    </span>
                  )}
                </div>
                {report?.error && (
                  <p className="text-xs text-[#2C1E16] mt-1">{report.error}</p>
                )}
              </div>
              <span className="text-xs font-mono text-[#5C4D44]">{count} raw</span>
            </div>
          );
        })}
      </div>

      {/* Segmented Pill Tabs & Source Filter */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div
            role="tablist"
            aria-label="Job lifecycle tabs"
            className="inline-flex flex-wrap rounded-full border border-[#E6DDD3] bg-[#FAF7F2] p-1 gap-1"
          >
            {(
              [
                { id: "all", label: `All (${tabCounts.all})` },
                { id: "searched", label: `Searched (${tabCounts.searched})` },
                { id: "saved", label: `Saved (${tabCounts.saved})` },
                { id: "applied", label: `Applied (${tabCounts.applied})` },
                { id: "interview", label: `Interview / Offer (${tabCounts.interview})` },
                { id: "archived", label: `Archived (${tabCounts.archived})` },
              ] as { id: LifecycleTab; label: string }[]
            ).map((tab) => (
              <button
                key={tab.id}
                role="tab"
                aria-selected={lifecycleTab === tab.id}
                type="button"
                onClick={() => setLifecycleTab(tab.id)}
                className={`px-3.5 py-1.5 rounded-full text-xs font-semibold transition-colors cursor-pointer ${
                  lifecycleTab === tab.id
                    ? "bg-[#2C1E16] text-[#FBF9F6] shadow-sm"
                    : "text-[#5C4D44] hover:text-[#2C1E16]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="inline-flex rounded-full border border-[#E6DDD3] bg-[#FFFFFF] p-1 gap-1">
            {(
              [
                { id: "all", label: `All Jobs (${allDisplayJobs.length})` },
                { id: "jobspy", label: `JobSpy (${jobspyCount})` },
                { id: "firecrawl", label: `Firecrawl (${firecrawlCount})` },
              ] as { id: ProviderFilter; label: string }[]
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveFilter(tab.id)}
                className={`px-3 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer ${
                  activeFilter === tab.id
                    ? "bg-[#F3ECE4] text-[#2C1E16] border border-[#E6DDD3]"
                    : "text-[#5C4D44] hover:text-[#2C1E16]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
          {duplicatesRemoved > 0 && (
            <span className="text-xs text-[#5C4D44]">
              {duplicatesRemoved} duplicate{duplicatesRemoved === 1 ? "" : "s"} merged across
              sources
            </span>
          )}
        </div>

        {filteredJobs.length === 0 && !anyLoading && (
          <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-8 text-center text-sm text-[#5C4D44]">
            No discovered jobs to display yet. Configure your role and click Search Jobs.
          </div>
        )}

        <div className="space-y-3">
          {filteredJobs.map((job) => {
            const isSaved = Boolean(savedJobIds[job.fingerprint] || job.saved_job_id);
            const isSaving = savingJobKey === job.fingerprint;
            return (
              <div
                key={job.fingerprint}
                className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-4 space-y-2.5"
              >
                <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-2">
                  <div>
                    <h3 className="text-base font-semibold text-[#2C1E16]">{job.title}</h3>
                    <p className="text-sm text-[#5C4D44]">
                      {job.company || "Company not specified"}
                      {job.location ? ` · ${job.location}` : ""}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="rounded-full px-2.5 py-0.5 text-[11px] font-semibold bg-[#FAF7F2] text-[#2C1E16] border border-[#E6DDD3]">
                      {job.lifecycle_status}
                    </span>
                    {job.providers.map((p) => (
                      <span
                        key={p}
                        className={`rounded-2xl px-2.5 py-0.5 text-xs font-medium ${
                          p === "jobspy"
                            ? "bg-[#F3ECE4] text-[#2C1E16] border border-[#E6DDD3]"
                            : "bg-[#FDF0DC] text-[#2C1E16] border border-[#E6DDD3]"
                        }`}
                      >
                        {p === "jobspy" ? "JobSpy" : "Firecrawl"}
                      </span>
                    ))}
                  </div>
                </div>

                {job.description && (
                  <p className="text-xs text-[#5C4D44] line-clamp-3 whitespace-pre-line">
                    {job.description}
                  </p>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <div className="flex flex-wrap gap-2 text-[11px] text-[#5C4D44]">
                    {job.searched_at && (
                      <span className="bg-[#FAF7F2] border border-[#E6DDD3] px-2 py-0.5 rounded">
                        Searched: {formatJobDate(job.searched_at)}
                      </span>
                    )}
                    {job.applied_at && (
                      <span className="bg-[#F3ECE4] border border-[#E6DDD3] px-2 py-0.5 rounded font-medium text-[#2C1E16]">
                        Applied: {formatJobDate(job.applied_at)}
                      </span>
                    )}
                    {job.source_labels.map((lbl) => (
                      <span key={lbl} className="bg-[#FAF7F2] border border-[#E6DDD3] px-2 py-0.5 rounded">
                        {lbl}
                      </span>
                    ))}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {job.source_url && (
                      <a
                        href={job.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] px-2.5 py-1 text-xs text-[#2C1E16] hover:bg-[#F3ECE4]"
                      >
                        Open Posting <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                    <button
                      type="button"
                      disabled={isSaving || isSaved}
                      onClick={() => handleSaveJob(job)}
                      className="inline-flex items-center gap-1 rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] px-2.5 py-1 text-xs text-[#2C1E16] hover:bg-[#F3ECE4] disabled:opacity-60"
                    >
                      {isSaved ? (
                        <>
                          <CheckCircle2 className="h-3 w-3 text-[#2C1E16]" /> Saved
                        </>
                      ) : (
                        <>
                          <BookmarkPlus className="h-3 w-3" /> Save Job
                        </>
                      )}
                    </button>
                    <button
                      type="button"
                      disabled={isSaving}
                      onClick={() => handleSaveJob(job, "/resume-studio")}
                      className="inline-flex items-center gap-1 rounded-2xl bg-[#2C1E16] text-[#FBF9F6] hover:bg-[#F3ECE4] hover:text-[#2C1E16] px-2.5 py-1 text-xs font-medium text-white disabled:opacity-50"
                    >
                      <FilePenLine className="h-3.5 w-3.5" /> Tailor PDF
                    </button>
                    <button
                      type="button"
                      disabled={markingAppliedKey === job.fingerprint || getLifecycleBucket(job.lifecycle_status) === "applied"}
                      onClick={() => handleMarkApplied(job)}
                      className="inline-flex items-center gap-1 rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] px-2.5 py-1 text-xs font-medium text-[#2C1E16] hover:bg-[#F3ECE4] disabled:opacity-50"
                    >
                      {getLifecycleBucket(job.lifecycle_status) === "applied" ? "Applied" : "Mark Applied"}
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        navigate(
                          `/outreach/contacts?company=${encodeURIComponent(job.company || "")}${
                            job.saved_job_id ? `&jobId=${job.saved_job_id}` : ""
                          }`
                        )
                      }
                      className="inline-flex items-center gap-1 rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] text-[#2C1E16] hover:bg-[#F3ECE4] px-2.5 py-1 text-xs font-medium"
                    >
                      Find Hiring Contacts
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

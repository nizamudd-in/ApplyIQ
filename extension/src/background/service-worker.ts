import { isExtensionMessage } from "../shared/messages";

interface SessionData {
  apiBaseUrl: string;
  accessToken: string;
  refreshToken: string;
  userEmail: string;
}

const SESSION_KEY = "jobpilot_ext_session";
const TAB_CTX_PREFIX = "jobpilot_tab_ctx_";
const PANEL_STATE_PREFIX = "jobpilot_panel_state_";

export function configureSidePanelBehavior(): void {
  if (typeof chrome !== "undefined" && chrome.sidePanel?.setPanelBehavior) {
    chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {
      // Ignore if sidePanel API is unavailable in the current environment
    });
  }
}

configureSidePanelBehavior();

if (typeof chrome !== "undefined" && chrome.runtime?.onInstalled) {
  chrome.runtime.onInstalled.addListener(() => {
    configureSidePanelBehavior();
  });
}

if (typeof chrome !== "undefined" && chrome.runtime?.onStartup) {
  chrome.runtime.onStartup.addListener(() => {
    configureSidePanelBehavior();
  });
}

interface TabContextMeta {
  contextId: string;
  jobId: string | null;
  jobTitle: string;
  company: string;
  sourceUrl: string;
  hasJd: boolean;
  expiresAt: number;
}

async function getTabContext(tabId?: number): Promise<TabContextMeta | null> {
  if (tabId === undefined) return null;
  const key = `${TAB_CTX_PREFIX}${tabId}`;
  const res = await chrome.storage.local.get(key);
  const ctx = res[key] as TabContextMeta | undefined;
  if (!ctx) return null;
  if (ctx.expiresAt <= Date.now()) {
    await chrome.storage.local.remove(key);
    return null;
  }
  return ctx;
}

async function saveTabContext(tabId: number | undefined, ctx: TabContextMeta): Promise<void> {
  if (tabId === undefined) return;
  await chrome.storage.local.set({ [`${TAB_CTX_PREFIX}${tabId}`]: ctx });
}

if (typeof chrome !== "undefined" && chrome.tabs?.onRemoved) {
  chrome.tabs.onRemoved.addListener((tabId) => {
    chrome.storage.local.remove([`${TAB_CTX_PREFIX}${tabId}`, `${PANEL_STATE_PREFIX}${tabId}`]);
  });
}

async function getSession(): Promise<SessionData | null> {
  const res = await chrome.storage.local.get(SESSION_KEY);
  return (res[SESSION_KEY] as SessionData | undefined) ?? null;
}

async function saveSession(session: SessionData): Promise<void> {
  await chrome.storage.local.set({ [SESSION_KEY]: session });
}

async function clearSession(): Promise<void> {
  await chrome.storage.local.remove(SESSION_KEY);
}

async function authenticatedFetch(
  path: string,
  options: RequestInit = {}
): Promise<Response> {
  const session = await getSession();
  if (!session) throw new Error("Not signed in.");

  const buildHeaders = (token: string) => {
    const h = new Headers(options.headers);
    h.set("Authorization", `Bearer ${token}`);
    return h;
  };

  let res = await fetchWithRetry(`${session.apiBaseUrl}${path}`, {
    ...options,
    headers: buildHeaders(session.accessToken),
  });

  if (res.status === 401 && session.refreshToken) {
    const refreshRes = await fetch(`${session.apiBaseUrl}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: session.refreshToken }),
    });
    if (refreshRes.ok) {
      const data = await refreshRes.json();
      const updated: SessionData = {
        apiBaseUrl: session.apiBaseUrl,
        accessToken: data.access_token,
        refreshToken: data.refresh_token,
        userEmail: data.user?.email || session.userEmail,
      };
      await saveSession(updated);
      res = await fetchWithRetry(`${session.apiBaseUrl}${path}`, {
        ...options,
        headers: buildHeaders(updated.accessToken),
      });
    } else {
      await clearSession();
      throw new Error("Session expired. Please sign out and sign in again.");
    }
  }

  return res;
}

async function fetchWithRetry(
  url: string,
  options: RequestInit,
  retries = 2,
  timeoutMs = 15000
): Promise<Response> {
  for (let attempt = 0; attempt <= retries; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetch(url, { ...options, signal: controller.signal });
      clearTimeout(timer);
      if (res.status >= 500 && attempt < retries) {
        await new Promise((r) => setTimeout(r, 400 * (attempt + 1)));
        continue;
      }
      return res;
    } catch (err) {
      clearTimeout(timer);
      if (attempt >= retries) throw err;
      await new Promise((r) => setTimeout(r, 400 * (attempt + 1)));
    }
  }
  throw new Error("Request failed after retries.");
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!isExtensionMessage(message)) return false;

  if (message.type === "GET_SESSION") {
    getSession().then((session) => sendResponse({ session }));
    return true;
  }

  if (message.type === "SIGN_OUT") {
    clearSession().then(() => sendResponse({ ok: true }));
    return true;
  }

  if (message.type === "SIGN_IN") {
    const { apiBaseUrl, email, password } = message.payload;
    const base = apiBaseUrl.replace(/\/$/, "");
    fetch(`${base}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    })
      .then(async (res) => {
        if (!res.ok) {
          const err = (await res.json().catch(() => ({}))) as { detail?: string };
          throw new Error(err.detail || `Login failed (${res.status})`);
        }
        return res.json();
      })
      .then(async (data) => {
        const session: SessionData = {
          apiBaseUrl: base,
          accessToken: data.access_token,
          refreshToken: data.refresh_token,
          userEmail: data.user.email,
        };
        await saveSession(session);
        sendResponse({ ok: true, session });
      })
      .catch((err) => {
        sendResponse({ ok: false, error: err instanceof Error ? err.message : "Login error" });
      });
    return true;
  }

  if (message.type === "AUTO_SAVE_JD_CONTEXT") {
    const { extraction } = message.payload;
    const tabId = sender.tab?.id;
    const tabKey = tabId !== undefined ? `tab_${tabId}` : "";
    saveTabContext(tabId, {
      contextId: "",
      jobId: null,
      jobTitle: extraction.job.job_title,
      company: extraction.job.company_name,
      sourceUrl: extraction.job.page_url,
      hasJd: extraction.job.job_description.trim().length >= 35,
      expiresAt: Date.now() + 24 * 60 * 60 * 1000,
    }).then(async () => {
      try {
        const res = await authenticatedFetch("/automation/contexts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            source_url: extraction.job.page_url,
            application_url: extraction.job.application_url || extraction.job.page_url,
            tab_key: tabKey,
            job_title: extraction.job.job_title,
            company: extraction.job.company_name,
            location: extraction.job.location,
            employment_type: extraction.job.employment_type,
            job_description: extraction.job.job_description,
            extraction_source: extraction.job.extraction_source,
            extraction_confidence: extraction.job.extraction_confidence,
          }),
        });
        if (res.ok) {
          const data = await res.json();
          if (data.has_jd) {
            await saveTabContext(tabId, {
              contextId: data.id,
              jobId: data.job_id,
              jobTitle: data.job_title,
              company: data.company,
              sourceUrl: data.source_url,
              hasJd: data.has_jd,
              expiresAt: new Date(data.expires_at).getTime(),
            });
          }
        }
      } catch {
        // user may not be signed in yet; local tab context is still preserved
      }
      sendResponse({ ok: true });
    });
    return true;
  }

  if (message.type === "SAVE_CONTEXT") {
    const { extraction, tabId } = message.payload;
    const tabKey = tabId !== undefined ? `tab_${tabId}` : "";
    authenticatedFetch("/automation/contexts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source_url: extraction.job.page_url,
        tab_key: tabKey,
        job_title: extraction.job.job_title,
        company: extraction.job.company_name,
        location: extraction.job.location,
        employment_type: extraction.job.employment_type,
        job_description: extraction.job.job_description,
        extraction_source: extraction.job.extraction_source,
        extraction_confidence: extraction.job.extraction_confidence,
      }),
    })
      .then(async (res) => {
        if (!res.ok) throw new Error(`Save context failed (${res.status})`);
        return res.json();
      })
      .then(async (data) => {
        if (data.has_jd) {
          await saveTabContext(tabId, {
            contextId: data.id,
            jobId: data.job_id,
            jobTitle: data.job_title,
            company: data.company,
            sourceUrl: data.source_url,
            hasJd: data.has_jd,
            expiresAt: new Date(data.expires_at).getTime(),
          });
        }
        sendResponse({ ok: true, data });
      })
      .catch((err) =>
        sendResponse({ ok: false, error: err instanceof Error ? err.message : "Context error" })
      );
    return true;
  }

  if (message.type === "RESOLVE_CONTEXT") {
    const { url, tabId, jobTitle, company } = message.payload;
    const tabKey = tabId !== undefined ? `tab_${tabId}` : "";
    getTabContext(tabId)
      .then(async (localCtx) => {
        const params = new URLSearchParams({ url, tab_key: tabKey });
        if (localCtx?.contextId) params.set("context_id", localCtx.contextId);
        if (jobTitle) params.set("job_title", jobTitle);
        if (company) params.set("company", company);
        const res = await authenticatedFetch(`/automation/contexts/resolve?${params.toString()}`);
        if (!res.ok) throw new Error(`Resolve failed (${res.status})`);
        return res.json();
      })
      .then((data) => sendResponse({ ok: true, data }))
      .catch((err) =>
        sendResponse({ ok: false, error: err instanceof Error ? err.message : "Resolve error" })
      );
    return true;
  }

  if (message.type === "PREPARE_APPLICATION") {
    const { extraction, idempotencyKey, tabId, contextId, includeCoverLetter } = message.payload;
    const tabKey = tabId !== undefined ? `tab_${tabId}` : "";
    getTabContext(tabId)
      .then((localCtx) =>
        authenticatedFetch("/automation/prepare-application", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            page_url: extraction.job.page_url,
            page_title: extraction.job.page_title,
            idempotency_key: idempotencyKey,
            context_id: contextId ?? localCtx?.contextId ?? null,
            tab_key: tabKey,
            extracted_page_content: {
              job_title: extraction.job.job_title,
              company_name: extraction.job.company_name,
              location: extraction.job.location,
              employment_type: extraction.job.employment_type,
              work_mode: extraction.job.work_mode,
              salary: extraction.job.salary,
              experience_requirements: extraction.job.experience_requirements,
              application_url: extraction.job.application_url,
              job_description: extraction.job.job_description,
              responsibilities: extraction.job.responsibilities,
              required_skills: extraction.job.required_skills,
              preferred_skills: extraction.job.preferred_skills,
              qualifications: extraction.job.qualifications,
              extraction_source: extraction.job.extraction_source,
              extraction_strategy: extraction.job.extraction_strategy,
              extraction_confidence: extraction.job.extraction_confidence,
              completeness_score: extraction.job.completeness_score,
              source_reliability: extraction.job.source_reliability,
              jd_status: extraction.job.jd_status,
              extraction_timestamp: extraction.job.extraction_timestamp,
              original_source_url: extraction.job.original_source_url,
              field_evidence: extraction.job.field_evidence,
            },
            application_fields: extraction.fields,
            user_preferences: {
              include_cover_letter: Boolean(includeCoverLetter),
            },
          }),
        })
      )
      .then(async (res) => {
        if (!res.ok) throw new Error(`Preparation failed (${res.status})`);
        return res.json();
      })
      .then((data) => sendResponse({ ok: true, data }))
      .catch((err) =>
        sendResponse({ ok: false, error: err instanceof Error ? err.message : "Prepare error" })
      );
    return true;
  }

  if (message.type === "GET_PREPARATION") {
    authenticatedFetch(`/automation/preparations/${message.payload.preparationId}`)
      .then(async (res) => {
        if (!res.ok) throw new Error(`Status check failed (${res.status})`);
        return res.json();
      })
      .then((data) => sendResponse({ ok: true, data }))
      .catch((err) =>
        sendResponse({ ok: false, error: err instanceof Error ? err.message : "Status error" })
      );
    return true;
  }

  if (message.type === "CANCEL_PREPARATION") {
    authenticatedFetch(`/automation/preparations/${message.payload.preparationId}/cancel`, {
      method: "POST",
    })
      .then(async (res) => {
        if (!res.ok) throw new Error(`Cancel failed (${res.status})`);
        return res.json();
      })
      .then((data) => sendResponse({ ok: true, data }))
      .catch((err) =>
        sendResponse({ ok: false, error: err instanceof Error ? err.message : "Cancel error" })
      );
    return true;
  }

  if (message.type === "DOWNLOAD_COVER_LETTER") {
    authenticatedFetch(
      `/automation/preparations/${message.payload.preparationId}/cover-letter/download`
    )
      .then(async (res) => {
        if (!res.ok) throw new Error(`Download failed (${res.status})`);
        const buf = await res.arrayBuffer();
        const bytes = Array.from(new Uint8Array(buf));
        return { bytes, filename: "cover_letter.pdf" };
      })
      .then((data) => sendResponse({ ok: true, data }))
      .catch((err) =>
        sendResponse({ ok: false, error: err instanceof Error ? err.message : "Download error" })
      );
    return true;
  }

  if (message.type === "DOWNLOAD_RESUME") {
    const fmt = message.payload.format || "pdf";
    authenticatedFetch(
      `/resumes/generated/${message.payload.tailoredResumeId}/download?format=${fmt}`
    )
      .then(async (res) => {
        if (!res.ok) throw new Error(`Download failed (${res.status})`);
        const cd = res.headers.get("content-disposition") || "";
        const match = cd.match(/filename="?([^";]+)"?/i);
        const buf = await res.arrayBuffer();
        const bytes = Array.from(new Uint8Array(buf));
        return {
          bytes,
          format: fmt,
          filename: match?.[1] || `Resume_v${message.payload.version}.${fmt}`,
        };
      })
      .then((data) => sendResponse({ ok: true, data }))
      .catch((err) =>
        sendResponse({ ok: false, error: err instanceof Error ? err.message : "Download error" })
      );
    return true;
  }

  if (message.type === "REPORT_AUTOFILL") {
    authenticatedFetch(
      `/automation/preparations/${message.payload.preparationId}/autofill-result`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(message.payload.report),
      }
    )
      .then(async (res) => {
        if (!res.ok) throw new Error(`Report failed (${res.status})`);
        return res.json();
      })
      .then((data) => sendResponse({ ok: true, data }))
      .catch((err) =>
        sendResponse({ ok: false, error: err instanceof Error ? err.message : "Report error" })
      );
    return true;
  }

  return false;
});

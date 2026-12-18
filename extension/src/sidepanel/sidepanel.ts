import type { ApprovedFieldMapping, AutofillReport } from "../content/autofill-engine";
import type { UndoReport } from "../content/undo-manager";
import {
  encodeFrameFieldId,
  groupMappingsByFrame,
  mergeAutofillReports,
  mergeUndoReports,
} from "../shared/frame-router";
import type { PageExtractionResult } from "../shared/schemas";
import {
  computeFieldSignature,
  loadFieldMemory,
  saveFieldMemoryEntry,
  type FieldMemoryMap,
} from "./field-memory";
import {
  createEmptyTabState,
  loadTabPanelState,
  mergeExtractionIntoTabState,
  saveTabPanelState,
  type MappingPreview,
  type PreparationPayload,
  type TabPanelState,
} from "./panel-state";

const closePanelBtn = document.getElementById("close-panel-btn") as HTMLButtonElement;
const connStatus = document.getElementById("conn-status")!;
const activeTabInfo = document.getElementById("active-tab-info")!;
const loginBox = document.getElementById("login-box")!;
const workspaceBox = document.getElementById("workspace-box")!;
const loginBtn = document.getElementById("login-btn")!;
const logoutBtn = document.getElementById("logout-btn")!;
const prepareBtn = document.getElementById("prepare-btn") as HTMLButtonElement;
const retryExtractBtn = document.getElementById("retry-extract-btn") as HTMLButtonElement;
const toggleJdBtn = document.getElementById("toggle-jd-btn") as HTMLButtonElement;
const manualJdBox = document.getElementById("manual-jd-box")!;
const manualJdInput = document.getElementById("manual-jd-input") as HTMLTextAreaElement;
const prepareManualJdBtn = document.getElementById("prepare-manual-jd-btn") as HTMLButtonElement;
const includeCoverLetterEl = document.getElementById("include-cover-letter") as HTMLInputElement;
const saveCtxBtn = document.getElementById("save-ctx-btn") as HTMLButtonElement;
const cancelBtn = document.getElementById("cancel-btn") as HTMLButtonElement;
const downloadResumeBtn = document.getElementById("download-resume-btn") as HTMLButtonElement;
const coverLetterBox = document.getElementById("cover-letter-box")!;
const coverLetterStatus = document.getElementById("cover-letter-status")!;
const coverLetterPreview = document.getElementById("cover-letter-preview") as HTMLTextAreaElement;
const copyCoverLetterBtn = document.getElementById("copy-cover-letter-btn") as HTMLButtonElement;
const downloadCoverLetterBtn = document.getElementById("download-cover-letter-btn") as HTMLButtonElement;
const autofillBtn = document.getElementById("autofill-btn") as HTMLButtonElement;
const undoAutofillBtn = document.getElementById("undo-autofill-btn") as HTMLButtonElement;
const loginError = document.getElementById("login-error")!;
const contextSummaryEl = document.getElementById("context-summary")!;
const jdDetailsEl = document.getElementById("jd-details")!;
const prepStatus = document.getElementById("prep-status")!;
const prepError = document.getElementById("prep-error")!;
const previewBox = document.getElementById("preview-box")!;
const resumeStatus = document.getElementById("resume-status")!;
const mappingsList = document.getElementById("mappings-list")!;
const autofillReportEl = document.getElementById("autofill-report")!;

let activeTabId: number | null = null;
let tabState: TabPanelState | null = null;
let currentResume: { id: string; version: number; format: "pdf" | "docx" } | null = null;
let fieldMemoryCache: FieldMemoryMap = {};
const lastFilledFrameIds = new Set<number>([0]);
const activePollingPrepIds = new Set<string>();
const cancelledPrepIds = new Set<string>();

// Explicit user-controlled closing only
closePanelBtn.addEventListener("click", () => {
  window.close();
});

function formatTabLabel(url: string, title: string): string {
  const cleanTitle = title.trim();
  if (cleanTitle) return `Active tab: ${cleanTitle}`;
  if (url) {
    try {
      return `Active tab: ${new URL(url).hostname}`;
    } catch {
      return `Active tab: ${url}`;
    }
  }
  return "Active tab";
}

function updateActiveTabHeader(url: string, title: string): void {
  activeTabInfo.textContent = formatTabLabel(url, title);
}

function captureDomIntoState(): void {
  if (!tabState) return;
  tabState.manualJdText = manualJdInput.value;
  tabState.manualJdOpen = manualJdBox.style.display !== "none";
  tabState.includeCoverLetter = includeCoverLetterEl.checked;
  tabState.prepStatusText = prepStatus.textContent || "";
  tabState.prepErrorText = prepError.textContent || "";
  tabState.autofillReportText = autofillReportEl.textContent || "";

  if (tabState.preparation) {
    for (const m of tabState.preparation.field_mappings) {
      const inputEl = mappingsList.querySelector<HTMLInputElement>(
        `input[data-field-id="${CSS.escape(m.field_id)}"]`
      );
      const skipEl = mappingsList.querySelector<HTMLInputElement>(
        `input[data-skip-id="${CSS.escape(m.field_id)}"]`
      );
      const assignEl = mappingsList.querySelector<HTMLSelectElement>(
        `select[data-manual-assign="${CSS.escape(m.field_id)}"]`
      );
      if (inputEl || skipEl || assignEl) {
        tabState.fieldEdits[m.field_id] = {
          value: inputEl ? inputEl.value : tabState.fieldEdits[m.field_id]?.value,
          skip: skipEl ? skipEl.checked : tabState.fieldEdits[m.field_id]?.skip,
          manualAssign: assignEl ? assignEl.value : tabState.fieldEdits[m.field_id]?.manualAssign,
        };
      }
    }
  }
}

async function persistCurrentTabState(): Promise<void> {
  if (!tabState) return;
  captureDomIntoState();
  await saveTabPanelState(tabState);
}

function renderExtractionSummary(extracted: PageExtractionResult): void {
  const conf = Math.round(extracted.job.extraction_confidence * 100);
  const comp = Math.round(extracted.job.completeness_score * 100);
  const jobLabel = extracted.job.job_title
    ? `${extracted.job.job_title}${extracted.job.company_name ? ` @ ${extracted.job.company_name}` : ""}`
    : "";
  if (jobLabel) {
    contextSummaryEl.innerHTML = `<div><strong>${escapeHtml(jobLabel)}</strong></div>`;
  } else {
    contextSummaryEl.innerHTML = "";
  }
  jdDetailsEl.innerHTML = `<div>Source: <strong>${escapeHtml(extracted.job.extraction_source)}</strong> · JD: <strong>${escapeHtml(extracted.job.jd_status)}</strong> · Confidence: <strong>${conf}%</strong> · Completeness: <strong>${comp}%</strong></div>`;
}

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderPreview(
  prep: PreparationPayload,
  state: TabPanelState
): void {
  state.currentPrepId = prep.preparation_id;
  state.preparation = prep;
  previewBox.style.display = "block";

  const jdStatus = prep.jd_status || (prep.has_jd ? "EXTRACTED" : "NOT_FOUND");
  const prepSt = prep.prep_status || (prep.has_jd ? "PREPARED" : "PROFILE_ONLY");
  const formSt = prep.form_status || "NOT_DETECTED";
  const recovered =
    prep.context_source === "PREVIOUS_JOB_PAGE" || prep.context_source === "SAVED_JOB";
  const jobLabel = prep.job?.title
    ? `${prep.job.title}${prep.job.company ? ` @ ${prep.job.company}` : ""}`
    : state.lastExtraction?.job.job_title
      ? `${state.lastExtraction.job.job_title}${state.lastExtraction.job.company_name ? ` @ ${state.lastExtraction.job.company_name}` : ""}`
      : "No specific job";

  const jdBadgeClass =
    jdStatus === "EXTRACTED" || jdStatus === "RECOVERED" ? "green" : "amber";
  const formBadgeClass = formSt === "READY_TO_AUTOFILL" ? "green" : "amber";

  contextSummaryEl.innerHTML = `
    <div><strong>${escapeHtml(jobLabel)}</strong></div>
    <div style="margin-top:4px;display:flex;flex-wrap:wrap;gap:4px;">
      <span class="badge ${jdBadgeClass}">JD: ${escapeHtml(jdStatus)}</span>
      <span class="badge">Prep: ${escapeHtml(prepSt)}</span>
      <span class="badge ${formBadgeClass}">Form: ${escapeHtml(formSt)}</span>
      ${recovered ? `<span class="badge green">Recovered from Previous Page</span>` : ""}
    </div>
  `;

  const conf = Math.round(
    (prep.jd_quality?.confidence_score ??
      prep.context_confidence ??
      state.lastExtraction?.job.extraction_confidence ??
      0) * 100
  );
  const comp = Math.round(
    (prep.jd_quality?.completeness_score ??
      state.lastExtraction?.job.completeness_score ??
      0) * 100
  );
  const src =
    prep.jd_quality?.extraction_source ||
    state.lastExtraction?.job.extraction_source ||
    prep.context_source ||
    "none";
  const skills =
    prep.jd_quality?.normalized_fields?.required_skills ||
    state.lastExtraction?.job.required_skills ||
    [];
  const resps =
    prep.jd_quality?.normalized_fields?.responsibilities ||
    state.lastExtraction?.job.responsibilities ||
    [];

  jdDetailsEl.innerHTML = `
    <div>Source: <strong>${escapeHtml(src)}</strong> · Confidence: <strong>${conf}%</strong> · Completeness: <strong>${comp}%</strong></div>
    ${skills.length ? `<div>Skills: ${escapeHtml(skills.slice(0, 6).join(", "))}</div>` : ""}
    ${resps.length ? `<div>Responsibilities: ${resps.length} extracted</div>` : ""}
  `;

  if (prep.job?.description && !manualJdInput.value.trim()) {
    manualJdInput.value = prep.job.description;
    state.manualJdText = prep.job.description;
  }

  if (prep.tailored_resume) {
    const fmt: "pdf" | "docx" = prep.tailored_resume.has_pdf ? "pdf" : "docx";
    currentResume = {
      id: prep.tailored_resume.id,
      version: prep.tailored_resume.version,
      format: fmt,
    };
    const label = fmt.toUpperCase();
    resumeStatus.innerHTML = `<span class="badge green">Tailored Resume v${prep.tailored_resume.version} Ready (${label})</span> — download and attach manually.`;
    downloadResumeBtn.textContent = `Download Tailored Resume (${label})`;
    downloadResumeBtn.style.display =
      prep.tailored_resume.has_pdf || prep.tailored_resume.has_docx ? "block" : "none";
  } else {
    currentResume = null;
    resumeStatus.innerHTML = `<span class="badge amber">Profile-Only Mode</span> — no job-specific tailored resume generated.`;
    downloadResumeBtn.style.display = "none";
  }

  if (prep.cover_letter?.text) {
    coverLetterBox.style.display = "block";
    const reasonLabel =
      prep.cover_letter.generated_reason === "form_detected"
        ? "Detected on form"
        : "User selected";
    coverLetterStatus.innerHTML = `<span class="badge green">Cover Letter Ready</span> <span class="badge">${reasonLabel}</span>`;
    coverLetterPreview.value = prep.cover_letter.text;
    downloadCoverLetterBtn.style.display = prep.cover_letter.has_pdf ? "block" : "none";
  } else {
    coverLetterBox.style.display = "none";
    coverLetterPreview.value = "";
    downloadCoverLetterBtn.style.display = "none";
  }

  mappingsList.innerHTML = "";
  const manualOptions = [
    "",
    "first_name",
    "last_name",
    "full_name",
    "email",
    "phone",
    "country_code",
    "linkedin_url",
    "github_url",
    "portfolio_url",
    "current_company",
    "current_job_title",
    "university",
    "degree",
    "skills",
    "cover_letter",
  ];

  for (const m of prep.field_mappings) {
    const row = document.createElement("div");
    row.className = "mapping-row";
    const mStatus =
      m.mapping_status ||
      (m.status === "READY" ? "MAPPED" : m.status === "UNMAPPED" ? "UNMAPPED" : "NEEDS_REVIEW");
    const isMapped = mStatus === "MAPPED";
    const visibleLabel = m.label || "(No visible label)";
    const controlType = m.control_type || "Input";
    const mappedField = m.normalized_key || m.semantic_field || "UNMAPPED";
    const evidence = m.label_evidence || "none";
    const confLabel =
      m.confidence_label ||
      ((m.confidence ?? 0) >= 0.85 ? "High" : (m.confidence ?? 0) >= 0.55 ? "Medium" : "Low");
    const prov =
      m.provenance ||
      (m.mapping_source === "policy_blocked"
        ? "POLICY_BLOCKED"
        : m.mapping_source === "ai_assisted" || m.mapping_source === "ai_option_resolver"
          ? "INFERRED"
          : isMapped
            ? "VERIFIED"
            : "UNMAPPED");
    const provClass = prov === "VERIFIED" ? "green" : "amber";
    const factCount = m.source_fact_ids?.length ?? 0;

    const savedEdit = state.fieldEdits[m.field_id];
    const sig = m.mapping_source !== "policy_blocked" ? computeFieldSignature(m) : "";
    const recalled = !m.proposed_value && sig ? fieldMemoryCache[sig]?.value : undefined;
    const currentValue =
      savedEdit?.value !== undefined ? savedEdit.value : m.proposed_value || recalled || "";
    const currentSkip =
      savedEdit?.skip !== undefined ? savedEdit.skip : m.status !== "READY" && !recalled;
    const currentManualAssign = savedEdit?.manualAssign ?? "";

    const unmappedDetails =
      mStatus === "UNMAPPED" || mStatus === "NEEDS_REVIEW"
        ? `<div class="muted" style="margin-top:3px">
             ID: <code>${escapeHtml(m.field_id)}</code>${m.section_heading ? ` · Section: ${escapeHtml(m.section_heading)}` : ""}${m.nearby_text ? ` · Nearby: ${escapeHtml(m.nearby_text)}` : ""}
           </div>
           <div class="muted">Reason: ${escapeHtml(m.reason)}</div>
           <div style="margin-top:4px;display:flex;gap:6px;align-items:center">
             <span class="muted">Manual assign:</span>
             <select data-manual-assign="${escapeHtml(m.field_id)}" style="background:#FFFFFF;color:#2C1E16;border:1px solid #E6DDD3;border-radius:8px;padding:3px 6px;font-size:11px">
               ${manualOptions
          .map(
            (opt) =>
              `<option value="${opt}" ${opt === currentManualAssign ? "selected" : ""}>${opt || "-- Select field --"}</option>`
          )
          .join("")}
             </select>
           </div>`
        : `<div class="muted">${escapeHtml(m.reason)}</div>`;

    const showValueInput =
      m.status === "READY" || mStatus === "NEEDS_REVIEW" || mStatus === "UNMAPPED";
    row.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
        <strong>${escapeHtml(visibleLabel)}</strong>
        <div style="display:flex;gap:4px;align-items:center;">
          ${prov !== "UNMAPPED" ? `<span class="badge ${provClass}">${escapeHtml(prov)}</span>` : ""}
          <span class="badge ${isMapped ? "green" : "amber"}">${escapeHtml(mStatus)}</span>
        </div>
      </div>
      <div class="muted" style="margin-top:2px">
        Control: ${escapeHtml(controlType)} · Mapped: <strong>${escapeHtml(mappedField)}</strong> · Evidence: ${escapeHtml(evidence)} · Confidence: ${escapeHtml(confLabel)}${factCount > 0 ? ` · Facts: ${factCount}` : ""}
      </div>
      ${unmappedDetails}
      ${showValueInput && m.status !== "USER_ACTION_REQUIRED"
        ? `<input type="text" data-field-id="${escapeHtml(m.field_id)}" value="${escapeHtml(currentValue)}" placeholder="${m.status === "READY" ? "" : "Enter value to fill (optional)"}" />
             <label class="muted"><input type="checkbox" data-skip-id="${escapeHtml(m.field_id)}" ${currentSkip ? "checked" : ""} /> Skip</label>`
        : ""
      }
    `;
    mappingsList.appendChild(row);
  }
}

function renderTabState(state: TabPanelState): void {
  updateActiveTabHeader(state.lastUrl, state.lastTitle);
  manualJdInput.value = state.manualJdText;
  manualJdBox.style.display = state.manualJdOpen ? "block" : "none";
  includeCoverLetterEl.checked = state.includeCoverLetter;
  prepStatus.textContent = state.prepStatusText;
  prepError.textContent = state.prepErrorText;
  autofillReportEl.textContent = state.autofillReportText;
  prepareBtn.disabled = state.isPreparing;
  cancelBtn.style.display = state.isPreparing ? "block" : "none";

  if (state.preparation) {
    renderPreview(state.preparation, state);
  } else {
    currentResume = null;
    previewBox.style.display = "none";
    mappingsList.innerHTML = "";
    coverLetterBox.style.display = "none";
    coverLetterPreview.value = "";
    downloadResumeBtn.style.display = "none";
    downloadCoverLetterBtn.style.display = "none";

    if (state.lastExtraction) {
      renderExtractionSummary(state.lastExtraction);
    } else {
      contextSummaryEl.innerHTML = "";
      jdDetailsEl.innerHTML = "";
    }
  }
}

async function switchToTab(tabId: number, url = "", title = ""): Promise<void> {
  if (activeTabId === tabId && tabState) {
    if (url) tabState.lastUrl = url;
    if (title) tabState.lastTitle = title;
    updateActiveTabHeader(tabState.lastUrl, tabState.lastTitle);
    return;
  }

  if (tabState && activeTabId !== null && activeTabId !== tabId) {
    await persistCurrentTabState();
  }

  activeTabId = tabId;
  const loaded = await loadTabPanelState(tabId);
  tabState = loaded ?? createEmptyTabState(tabId, url, title);
  if (url && !tabState.lastUrl) tabState.lastUrl = url;
  if (title && !tabState.lastTitle) tabState.lastTitle = title;

  renderTabState(tabState);

  if (tabState.isPreparing && tabState.currentPrepId && !activePollingPrepIds.has(tabState.currentPrepId)) {
    void pollPreparation(tabState.tabId, tabState.currentPrepId);
  }
}

function renderSession(session: { userEmail: string } | null) {
  if (session) {
    connStatus.textContent = `Connected as ${session.userEmail}`;
    loginBox.style.display = "none";
    workspaceBox.style.display = "block";
  } else {
    connStatus.textContent = "Not signed in";
    loginBox.style.display = "block";
    workspaceBox.style.display = "none";
  }
}

chrome.runtime.sendMessage({ type: "GET_SESSION" }, (res) => {
  renderSession(res?.session ?? null);
});

void loadFieldMemory().then((mem) => {
  fieldMemoryCache = mem;
});

chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
  const tab = tabs[0];
  if (tab?.id !== undefined) {
    void switchToTab(tab.id, tab.url || "", tab.title || "");
  }
});

chrome.tabs.onActivated.addListener((activeInfo) => {
  chrome.tabs.get(activeInfo.tabId, (tab) => {
    if (chrome.runtime.lastError || !tab?.id) return;
    void switchToTab(tab.id, tab.url || "", tab.title || "");
  });
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (tabId !== activeTabId || !tabState) return;
  if (changeInfo.url || changeInfo.title || changeInfo.status === "complete") {
    if (tab.url) tabState.lastUrl = tab.url;
    if (tab.title) tabState.lastTitle = tab.title;
    updateActiveTabHeader(tabState.lastUrl, tabState.lastTitle);
    if (changeInfo.status === "complete" && tabState.preparation) {
      const msg = "Page updated — click Analyze & Prepare to map new step fields.";
      tabState.prepStatusText = msg;
      prepStatus.textContent = msg;
    }
    void saveTabPanelState(tabState);
  }
});

// Persist user edits to field mappings, manual JD, and preferences immediately
mappingsList.addEventListener("input", (e) => {
  if (!tabState) return;
  const target = e.target as HTMLElement;
  const fieldId = target.getAttribute("data-field-id");
  if (fieldId && target instanceof HTMLInputElement) {
    tabState.fieldEdits[fieldId] = {
      ...tabState.fieldEdits[fieldId],
      value: target.value,
    };
    const matchedMapping = tabState.preparation?.field_mappings.find((m) => m.field_id === fieldId);
    if (matchedMapping && matchedMapping.mapping_source !== "policy_blocked" && target.value.trim()) {
      const sig = computeFieldSignature(matchedMapping);
      if (sig) {
        fieldMemoryCache[sig] = { value: target.value.trim(), updatedAt: Date.now() };
        void saveFieldMemoryEntry(sig, target.value.trim());
      }
    }
    void saveTabPanelState(tabState);
  }
});

mappingsList.addEventListener("change", (e) => {
  if (!tabState) return;
  const target = e.target as HTMLElement;
  const skipId = target.getAttribute("data-skip-id");
  if (skipId && target instanceof HTMLInputElement) {
    tabState.fieldEdits[skipId] = {
      ...tabState.fieldEdits[skipId],
      skip: target.checked,
    };
    void saveTabPanelState(tabState);
    return;
  }
  const assignId = target.getAttribute("data-manual-assign");
  if (assignId && target instanceof HTMLSelectElement) {
    tabState.fieldEdits[assignId] = {
      ...tabState.fieldEdits[assignId],
      manualAssign: target.value,
    };
    void saveTabPanelState(tabState);
  }
});

manualJdInput.addEventListener("input", () => {
  if (!tabState) return;
  tabState.manualJdText = manualJdInput.value;
  void saveTabPanelState(tabState);
});

includeCoverLetterEl.addEventListener("change", () => {
  if (!tabState) return;
  tabState.includeCoverLetter = includeCoverLetterEl.checked;
  void saveTabPanelState(tabState);
});

loginBtn.addEventListener("click", async () => {
  loginError.textContent = "";
  const apiBaseUrl = (document.getElementById("api-url") as HTMLInputElement).value.trim();
  const email = (document.getElementById("email") as HTMLInputElement).value.trim();
  const password = (document.getElementById("password") as HTMLInputElement).value;

  try {
    const apiOrigin = new URL(apiBaseUrl).origin;
    await chrome.permissions.request({ origins: [`${apiOrigin}/*`] });
  } catch {
    // ignore if already granted or invalid URL (handled by fetch)
  }

  chrome.runtime.sendMessage(
    { type: "SIGN_IN", payload: { apiBaseUrl, email, password } },
    (res) => {
      if (res?.ok) renderSession(res.session);
      else loginError.textContent = res?.error || "Sign in failed";
    }
  );
});

logoutBtn.addEventListener("click", () => {
  chrome.runtime.sendMessage({ type: "SIGN_OUT" }, () => renderSession(null));
});

async function sendMessageToTabWithRetry<T>(
  tabId: number,
  message: unknown,
  tabUrl?: string,
  frameId?: number
): Promise<T> {
  const sendOnce = () =>
    new Promise<T>((resolve, reject) => {
      const cb = (res: unknown) => {
        if (chrome.runtime.lastError) {
          reject(new Error(chrome.runtime.lastError.message));
          return;
        }
        resolve(res as T);
      };
      if (typeof frameId === "number") {
        chrome.tabs.sendMessage(tabId, message, { frameId }, cb);
      } else {
        chrome.tabs.sendMessage(tabId, message, cb);
      }
    });

  try {
    return await sendOnce();
  } catch {
    const target: chrome.scripting.InjectionTarget =
      typeof frameId === "number" ? { tabId, frameIds: [frameId] } : { tabId, allFrames: true };
    try {
      await chrome.scripting.executeScript({
        target,
        files: ["content-script.js"],
      });
    } catch (injectErr) {
      if (tabUrl && /^https?:\/\//i.test(tabUrl)) {
        const origin = new URL(tabUrl).origin;
        const granted = await chrome.permissions.request({ origins: [`${origin}/*`] });
        if (granted) {
          await chrome.scripting.executeScript({
            target,
            files: ["content-script.js"],
          });
          return sendOnce();
        }
      }
      throw injectErr;
    }
    return sendOnce();
  }
}

async function discoverTabFrameIds(tabId: number): Promise<number[]> {
  if (!chrome.scripting?.executeScript) return [0];
  try {
    await chrome.scripting.executeScript({
      target: { tabId, allFrames: true },
      files: ["content-script.js"],
    });
    const results = await chrome.scripting.executeScript({
      target: { tabId, allFrames: true },
      func: () => true,
    });
    const ids = Array.from(
      new Set(results.map((r) => r.frameId).filter((id): id is number => typeof id === "number"))
    );
    return ids.length > 0 ? ids : [0];
  } catch {
    return [0];
  }
}

cancelBtn.addEventListener("click", () => {
  const prepId = tabState?.currentPrepId;
  if (prepId) {
    cancelledPrepIds.add(prepId);
    chrome.runtime.sendMessage({
      type: "CANCEL_PREPARATION",
      payload: { preparationId: prepId },
    });
  }
  if (tabState) {
    tabState.isPreparing = false;
    tabState.prepStatusText = "Cancelled.";
    void saveTabPanelState(tabState);
  }
  prepareBtn.disabled = false;
  cancelBtn.style.display = "none";
  prepStatus.textContent = "Cancelled.";
});

copyCoverLetterBtn.addEventListener("click", async () => {
  if (!coverLetterPreview.value) return;
  try {
    await navigator.clipboard.writeText(coverLetterPreview.value);
    copyCoverLetterBtn.textContent = "Copied!";
    setTimeout(() => {
      copyCoverLetterBtn.textContent = "Copy Cover Letter";
    }, 1500);
  } catch {
    prepError.textContent = "Could not copy cover letter to clipboard.";
  }
});

downloadCoverLetterBtn.addEventListener("click", () => {
  const prepId = tabState?.currentPrepId;
  if (!prepId) return;
  chrome.runtime.sendMessage(
    {
      type: "DOWNLOAD_COVER_LETTER",
      payload: { preparationId: prepId },
    },
    (res) => {
      if (!res?.ok || !res.data) {
        prepError.textContent = res?.error || "Cover letter download failed";
        return;
      }
      const bytes = new Uint8Array(res.data.bytes as number[]);
      const blob = new Blob([bytes], { type: "application/pdf" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = res.data.filename;
      a.click();
      URL.revokeObjectURL(url);
    }
  );
});

downloadResumeBtn.addEventListener("click", () => {
  if (!currentResume) return;
  chrome.runtime.sendMessage(
    {
      type: "DOWNLOAD_RESUME",
      payload: {
        tailoredResumeId: currentResume.id,
        version: currentResume.version,
        format: currentResume.format,
      },
    },
    (res) => {
      if (!res?.ok || !res.data) {
        prepError.textContent = res?.error || "Resume download failed";
        return;
      }
      const bytes = new Uint8Array(res.data.bytes as number[]);
      const mime =
        res.data.format === "pdf"
          ? "application/pdf"
          : "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
      const blob = new Blob([bytes], { type: mime });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = res.data.filename;
      a.click();
      URL.revokeObjectURL(url);
    }
  );
});

saveCtxBtn.addEventListener("click", async () => {
  prepError.textContent = "";
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.id) throw new Error("No active tab.");
    await switchToTab(tab.id, tab.url || "", tab.title || "");
    const res = await sendMessageToTabWithRetry<{ payload?: PageExtractionResult }>(
      tab.id,
      { type: "EXTRACT_PAGE" },
      tab.url
    );
    if (!res?.payload) throw new Error("Page extraction failed.");
    const extracted = res.payload;
    if (tabState) {
      tabState = mergeExtractionIntoTabState(tabState, extracted);
      await saveTabPanelState(tabState);
    }
    const saved = await new Promise<{ ok: boolean; data?: any; error?: string }>((resolve) => {
      chrome.runtime.sendMessage(
        { type: "SAVE_CONTEXT", payload: { extraction: extracted, tabId: tab.id } },
        resolve
      );
    });
    if (!saved.ok || !saved.data) throw new Error(saved.error || "Failed to save context.");
    const msg = saved.data.has_jd
      ? `Saved JD context for "${saved.data.job_title || "Role"}". Navigate to the application form and click Analyze & Prepare.`
      : "No JD found on this page to save.";
    prepStatus.textContent = msg;
    if (tabState) {
      tabState.prepStatusText = msg;
      await saveTabPanelState(tabState);
    }
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Context save error";
    prepError.textContent = msg;
    if (tabState) {
      tabState.prepErrorText = msg;
      await saveTabPanelState(tabState);
    }
  }
});

async function extractActiveTab(): Promise<{ tabId: number; extracted: PageExtractionResult }> {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) throw new Error("No active tab.");
  if (tab.url && /^(chrome|edge|about):/i.test(tab.url)) {
    throw new Error("Cannot scan browser internal pages. Open a job posting tab.");
  }
  await switchToTab(tab.id, tab.url || "", tab.title || "");
  const frameIds = await discoverTabFrameIds(tab.id);
  const topRes = await sendMessageToTabWithRetry<{ payload?: PageExtractionResult }>(
    tab.id,
    { type: "EXTRACT_PAGE" },
    tab.url,
    0
  );
  if (!topRes?.payload) throw new Error("Page extraction failed.");
  const extracted: PageExtractionResult = {
    job: topRes.payload.job,
    fields: [...topRes.payload.fields],
    warnings: [...topRes.payload.warnings],
  };

  for (const fid of frameIds) {
    if (fid === 0) continue;
    try {
      const subRes = await sendMessageToTabWithRetry<{ payload?: PageExtractionResult }>(
        tab.id,
        { type: "EXTRACT_PAGE" },
        tab.url,
        fid
      );
      if (subRes?.payload?.fields?.length) {
        for (const f of subRes.payload.fields) {
          extracted.fields.push({
            ...f,
            field_id: encodeFrameFieldId(fid, f.field_id),
          });
        }
        for (const w of subRes.payload.warnings) {
          if (!extracted.warnings.includes(w)) extracted.warnings.push(w);
        }
      }
    } catch {
      // Ignore unreachable cross-origin/sandboxed subframes
    }
  }

  if (tabState) {
    tabState = mergeExtractionIntoTabState(tabState, extracted);
    manualJdInput.value = tabState.manualJdText;
    await saveTabPanelState(tabState);
  }
  renderExtractionSummary(extracted);
  return { tabId: tab.id, extracted };
}

async function pollPreparation(targetTabId: number, prepId: string): Promise<void> {
  if (activePollingPrepIds.has(prepId)) return;
  activePollingPrepIds.add(prepId);
  try {
    let completed = false;
    let lastStatus = "CREATED";
    for (let i = 0; i < 120; i++) {
      if (cancelledPrepIds.has(prepId)) {
        completed = true;
        break;
      }
      await new Promise((r) => setTimeout(r, 1000));
      if (cancelledPrepIds.has(prepId)) {
        completed = true;
        break;
      }
      const statusRes = await new Promise<{ ok: boolean; data?: PreparationPayload; error?: string }>(
        (resolve) => {
          chrome.runtime.sendMessage(
            { type: "GET_PREPARATION", payload: { preparationId: prepId } },
            resolve
          );
        }
      );
      if (!statusRes.ok || !statusRes.data) throw new Error(statusRes.error || "Polling error");
      const st = statusRes.data.status || "CREATED";
      lastStatus = st;
      const statusMsg = `Status: ${st}`;

      const targetState =
        activeTabId === targetTabId && tabState
          ? tabState
          : (await loadTabPanelState(targetTabId)) ?? createEmptyTabState(targetTabId);
      targetState.prepStatusText = statusMsg;
      await saveTabPanelState(targetState);

      if (activeTabId === targetTabId) {
        prepStatus.textContent = statusMsg;
      }

      if (st === "READY_TO_AUTOFILL") {
        targetState.isPreparing = false;
        targetState.preparation = statusRes.data;
        targetState.prepErrorText = "";
        await saveTabPanelState(targetState);
        if (activeTabId === targetTabId && tabState) {
          tabState = targetState;
          renderPreview(statusRes.data, tabState);
          prepareBtn.disabled = false;
          cancelBtn.style.display = "none";
        }
        completed = true;
        break;
      }
      if (st === "FAILED" || st === "CANCELLED") {
        throw new Error(statusRes.data.error_message || `Preparation ${st}`);
      }
    }
    if (!completed) {
      throw new Error(`Timed out waiting for preparation (last status: ${lastStatus}).`);
    }
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Preparation error";
    const targetState =
      activeTabId === targetTabId && tabState
        ? tabState
        : (await loadTabPanelState(targetTabId)) ?? createEmptyTabState(targetTabId);
    targetState.isPreparing = false;
    targetState.prepErrorText = msg;
    await saveTabPanelState(targetState);
    if (activeTabId === targetTabId) {
      prepError.textContent = msg;
      prepareBtn.disabled = false;
      cancelBtn.style.display = "none";
    }
  } finally {
    activePollingPrepIds.delete(prepId);
    cancelledPrepIds.delete(prepId);
  }
}

async function runPreparation(extracted: PageExtractionResult, tabId: number): Promise<void> {
  if (extracted.job.job_description.trim().length >= 50) {
    await new Promise((resolve) => {
      chrome.runtime.sendMessage(
        { type: "SAVE_CONTEXT", payload: { extraction: extracted, tabId } },
        resolve
      );
    });
  }

  if (tabState) {
    tabState.isPreparing = true;
    tabState.prepStatusText = "Starting preparation...";
    tabState.prepErrorText = "";
    await saveTabPanelState(tabState);
  }
  prepStatus.textContent = "Starting preparation...";

  const idempotencyKey = crypto.randomUUID();
  const prepRes = await new Promise<{ ok: boolean; data?: { preparation_id: string }; error?: string }>(
    (resolve) => {
      chrome.runtime.sendMessage(
        {
          type: "PREPARE_APPLICATION",
          payload: {
            extraction: extracted,
            idempotencyKey,
            tabId,
            includeCoverLetter: includeCoverLetterEl.checked,
          },
        },
        resolve
      );
    }
  );
  if (!prepRes.ok || !prepRes.data) throw new Error(prepRes.error || "Preparation failed");

  const prepId = prepRes.data.preparation_id;
  if (tabState && tabState.tabId === tabId) {
    tabState.currentPrepId = prepId;
    await saveTabPanelState(tabState);
  }

  await pollPreparation(tabId, prepId);
}

retryExtractBtn.addEventListener("click", async () => {
  prepError.textContent = "";
  prepStatus.textContent = "Retrying extraction...";
  try {
    const { extracted } = await extractActiveTab();
    const msg = `Extracted (${extracted.job.jd_status}) via ${extracted.job.extraction_source}.`;
    prepStatus.textContent = msg;
    if (tabState) {
      tabState.prepStatusText = msg;
      tabState.prepErrorText = "";
      await saveTabPanelState(tabState);
    }
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Retry extraction error";
    prepError.textContent = msg;
    if (tabState) {
      tabState.prepErrorText = msg;
      await saveTabPanelState(tabState);
    }
  }
});

toggleJdBtn.addEventListener("click", () => {
  const nextOpen = manualJdBox.style.display === "none";
  manualJdBox.style.display = nextOpen ? "block" : "none";
  if (tabState) {
    tabState.manualJdOpen = nextOpen;
    void saveTabPanelState(tabState);
  }
});

prepareManualJdBtn.addEventListener("click", async () => {
  prepError.textContent = "";
  const manualText = manualJdInput.value.trim();
  if (manualText.length < 35) {
    prepError.textContent = "Please paste a valid job description (at least 35 characters).";
    return;
  }
  prepareBtn.disabled = true;
  cancelBtn.style.display = "block";
  try {
    const { tabId, extracted } = await extractActiveTab();
    const overridden: PageExtractionResult = {
      ...extracted,
      job: {
        ...extracted.job,
        job_description: manualText,
        extraction_source: "manual",
        extraction_strategy: "manual:user_paste",
        extraction_confidence: 0.95,
        completeness_score: manualText.length >= 150 ? 0.9 : 0.6,
        jd_status: manualText.length >= 150 ? "EXTRACTED" : "PARTIAL",
      },
    };
    await runPreparation(overridden, tabId);
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Manual JD preparation error";
    prepError.textContent = msg;
    if (tabState) {
      tabState.isPreparing = false;
      tabState.prepErrorText = msg;
      await saveTabPanelState(tabState);
    }
    prepareBtn.disabled = false;
    cancelBtn.style.display = "none";
  }
});

prepareBtn.addEventListener("click", async () => {
  prepError.textContent = "";
  prepareBtn.disabled = true;
  cancelBtn.style.display = "block";
  prepStatus.textContent = "Extracting page...";

  try {
    const { tabId, extracted } = await extractActiveTab();
    await runPreparation(extracted, tabId);
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Preparation error";
    prepError.textContent = msg;
    if (tabState) {
      tabState.isPreparing = false;
      tabState.prepErrorText = msg;
      await saveTabPanelState(tabState);
    }
    prepareBtn.disabled = false;
    cancelBtn.style.display = "none";
  }
});

autofillBtn.addEventListener("click", async () => {
  const prepId = tabState?.currentPrepId;
  const currentMappings: MappingPreview[] = tabState?.preparation?.field_mappings ?? [];
  if (!prepId) return;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) return;

  const approved: ApprovedFieldMapping[] = [];
  const needsInput: string[] = [];

  for (const m of currentMappings) {
    if (m.status === "USER_ACTION_REQUIRED") {
      if (m.candidate_field === "tailored_resume:file" && currentResume) {
        try {
          const dlRes = await new Promise<{
            ok?: boolean;
            data?: { bytes: number[]; filename: string; format: string };
          }>((resolve) => {
            chrome.runtime.sendMessage(
              {
                type: "DOWNLOAD_RESUME",
                payload: {
                  tailoredResumeId: currentResume!.id,
                  version: currentResume!.version,
                  format: currentResume!.format,
                },
              },
              resolve
            );
          });
          if (dlRes?.ok && dlRes.data?.bytes?.length) {
            approved.push({
              field_id: m.field_id,
              value: "",
              fileAttachment: {
                name: dlRes.data.filename,
                mimeType:
                  dlRes.data.format === "pdf"
                    ? "application/pdf"
                    : "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                bytes: dlRes.data.bytes,
              },
            });
          }
        } catch {
          // Fall back to manual upload if file fetch fails
        }
      }
      continue;
    }

    const inputEl = mappingsList.querySelector<HTMLInputElement>(
      `input[data-field-id="${CSS.escape(m.field_id)}"]`
    );
    const skipEl = mappingsList.querySelector<HTMLInputElement>(
      `input[data-skip-id="${CSS.escape(m.field_id)}"]`
    );
    const val = inputEl?.value ?? m.proposed_value;
    const isSkipped = Boolean(skipEl?.checked);

    if (m.status === "NEEDS_USER_INPUT" && (!val || isSkipped)) {
      needsInput.push(m.field_id);
      continue;
    }
    if (!val && m.status !== "READY") continue;

    approved.push({
      field_id: m.field_id,
      value: val,
      skip: isSkipped,
    });
  }

  try {
    const byFrame = groupMappingsByFrame(approved);
    if (byFrame.size === 0) byFrame.set(0, []);
    const frameReports: Array<{ frameId: number; report: AutofillReport }> = [];
    lastFilledFrameIds.clear();

    for (const [fid, frameMappings] of byFrame.entries()) {
      const res = await sendMessageToTabWithRetry<{ payload?: AutofillReport }>(
        tab.id,
        {
          type: "PERFORM_AUTOFILL",
          payload: { mappings: frameMappings, needsUserInputIds: fid === 0 ? needsInput : [] },
        },
        tab.url,
        fid
      );
      if (res?.payload) {
        frameReports.push({ frameId: fid, report: res.payload });
        if (res.payload.filled.length > 0) lastFilledFrameIds.add(fid);
      }
    }
    if (frameReports.length === 0) return;
    const report = mergeAutofillReports(frameReports, needsInput);
    const condCount = report.newly_revealed_fields?.length ?? 0;
    const condSuffix =
      condCount > 0
        ? ` ${condCount} conditional field(s) appeared — click Analyze & Prepare to map them.`
        : "";
    const reportText = `Filled: ${report.filled.length}, Skipped: ${report.skipped.length}, Failed: ${report.failed.length}, Needs input: ${report.needs_user_input.length}. Resume: ${report.resume_attachment}. Submitted: ${report.submission_performed}.${condSuffix}`;
    autofillReportEl.textContent = reportText;
    undoAutofillBtn.style.display = report.filled.length > 0 ? "block" : "none";
    if (tabState) {
      tabState.autofillReportText = reportText;
      await saveTabPanelState(tabState);
    }
    chrome.runtime.sendMessage({
      type: "REPORT_AUTOFILL",
      payload: { preparationId: prepId, report },
    });
  } catch (err) {
    prepError.textContent = err instanceof Error ? err.message : "Autofill failed";
  }
});

undoAutofillBtn.addEventListener("click", async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) return;
  try {
    const frameUndoReports: Array<{ frameId: number; report: UndoReport }> = [];
    const targetFrames = lastFilledFrameIds.size > 0 ? Array.from(lastFilledFrameIds) : [0];
    for (const fid of targetFrames) {
      const res = await sendMessageToTabWithRetry<{ payload?: UndoReport }>(
        tab.id,
        { type: "UNDO_AUTOFILL" },
        tab.url,
        fid
      );
      if (res?.payload) frameUndoReports.push({ frameId: fid, report: res.payload });
    }
    if (frameUndoReports.length === 0) return;
    const report = mergeUndoReports(frameUndoReports);
    const undoText = `Undone: restored ${report.restored.length} field(s).`;
    autofillReportEl.textContent = undoText;
    undoAutofillBtn.style.display = "none";
    if (tabState) {
      tabState.autofillReportText = undoText;
      await saveTabPanelState(tabState);
    }
  } catch (err) {
    prepError.textContent = err instanceof Error ? err.message : "Undo failed";
  }
});

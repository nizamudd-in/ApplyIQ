import type { ApprovedFieldMapping, AutofillReport } from "../content/autofill-engine";
import type { PageExtractionResult } from "../shared/schemas";

interface MappingPreview {
  field_id: string;
  candidate_field: string;
  proposed_value: string;
  status: string;
  reason: string;
}

const connStatus = document.getElementById("conn-status")!;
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
const saveCtxBtn = document.getElementById("save-ctx-btn") as HTMLButtonElement;
const cancelBtn = document.getElementById("cancel-btn") as HTMLButtonElement;
const downloadResumeBtn = document.getElementById("download-resume-btn") as HTMLButtonElement;
const autofillBtn = document.getElementById("autofill-btn") as HTMLButtonElement;
const loginError = document.getElementById("login-error")!;
const contextSummaryEl = document.getElementById("context-summary")!;
const jdDetailsEl = document.getElementById("jd-details")!;
const prepStatus = document.getElementById("prep-status")!;
const prepError = document.getElementById("prep-error")!;
const previewBox = document.getElementById("preview-box")!;
const resumeStatus = document.getElementById("resume-status")!;
const mappingsList = document.getElementById("mappings-list")!;
const autofillReportEl = document.getElementById("autofill-report")!;

let currentPrepId: string | null = null;
let currentResume: { id: string; version: number; format: "pdf" | "docx" } | null = null;
let currentMappings: MappingPreview[] = [];
let lastExtraction: PageExtractionResult | null = null;
let cancelRequested = false;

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

function renderPreview(prep: {
  preparation_id: string;
  context_source?: string;
  preparation_mode?: string;
  has_jd?: boolean;
  context_confidence?: number;
  jd_status?: string;
  prep_status?: string;
  form_status?: string;
  jd_quality?: {
    completeness_score?: number;
    confidence_score?: number;
    extraction_source?: string;
    normalized_fields?: {
      responsibilities?: string[];
      required_skills?: string[];
    };
  };
  job?: { title?: string; company?: string; description?: string } | null;
  tailored_resume?: { id: string; version: number; has_docx: boolean; has_pdf?: boolean } | null;
  field_mappings: MappingPreview[];
}) {
  currentPrepId = prep.preparation_id;
  currentMappings = prep.field_mappings;
  previewBox.style.display = "block";

  const jdStatus = prep.jd_status || (prep.has_jd ? "EXTRACTED" : "NOT_FOUND");
  const prepSt = prep.prep_status || (prep.has_jd ? "PREPARED" : "PROFILE_ONLY");
  const formSt = prep.form_status || "NOT_DETECTED";
  const recovered =
    prep.context_source === "PREVIOUS_JOB_PAGE" || prep.context_source === "SAVED_JOB";
  const jobLabel = prep.job?.title
    ? `${prep.job.title}${prep.job.company ? ` @ ${prep.job.company}` : ""}`
    : lastExtraction?.job.job_title
      ? `${lastExtraction.job.job_title}${lastExtraction.job.company_name ? ` @ ${lastExtraction.job.company_name}` : ""}`
      : "No specific job";

  const jdBadgeClass =
    jdStatus === "EXTRACTED" || jdStatus === "RECOVERED" ? "green" : "amber";
  const formBadgeClass = formSt === "READY_TO_AUTOFILL" ? "green" : "amber";

  contextSummaryEl.innerHTML = `
    <div><strong>${jobLabel}</strong></div>
    <div style="margin-top:4px;display:flex;flex-wrap:wrap;gap:4px;">
      <span class="badge ${jdBadgeClass}">JD: ${jdStatus}</span>
      <span class="badge">Prep: ${prepSt}</span>
      <span class="badge ${formBadgeClass}">Form: ${formSt}</span>
      ${recovered ? `<span class="badge green">Recovered from Previous Page</span>` : ""}
    </div>
  `;

  const conf = Math.round(
    ((prep.jd_quality?.confidence_score ?? prep.context_confidence ?? lastExtraction?.job.extraction_confidence ?? 0) * 100)
  );
  const comp = Math.round(
    ((prep.jd_quality?.completeness_score ?? lastExtraction?.job.completeness_score ?? 0) * 100)
  );
  const src =
    prep.jd_quality?.extraction_source ||
    lastExtraction?.job.extraction_source ||
    prep.context_source ||
    "none";
  const skills =
    prep.jd_quality?.normalized_fields?.required_skills ||
    lastExtraction?.job.required_skills ||
    [];
  const resps =
    prep.jd_quality?.normalized_fields?.responsibilities ||
    lastExtraction?.job.responsibilities ||
    [];

  jdDetailsEl.innerHTML = `
    <div>Source: <strong>${src}</strong> · Confidence: <strong>${conf}%</strong> · Completeness: <strong>${comp}%</strong></div>
    ${skills.length ? `<div>Skills: ${skills.slice(0, 6).join(", ")}</div>` : ""}
    ${resps.length ? `<div>Responsibilities: ${resps.length} extracted</div>` : ""}
  `;

  if (prep.job?.description && !manualJdInput.value.trim()) {
    manualJdInput.value = prep.job.description;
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

  mappingsList.innerHTML = "";
  for (const m of prep.field_mappings) {
    const row = document.createElement("div");
    row.className = "mapping-row";
    const isReady = m.status === "READY";
    row.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong>${m.field_id}</strong>
        <span class="badge ${isReady ? "green" : "amber"}">${m.status}</span>
      </div>
      <div class="muted">${m.reason}</div>
      ${
        isReady
          ? `<input type="text" data-field-id="${m.field_id}" value="${m.proposed_value.replace(/"/g, "&quot;")}" />
             <label class="muted"><input type="checkbox" data-skip-id="${m.field_id}" /> Skip</label>`
          : ""
      }
    `;
    mappingsList.appendChild(row);
  }
}

cancelBtn.addEventListener("click", () => {
  cancelRequested = true;
  if (currentPrepId) {
    chrome.runtime.sendMessage({
      type: "CANCEL_PREPARATION",
      payload: { preparationId: currentPrepId },
    });
  }
  cancelBtn.style.display = "none";
  prepStatus.textContent = "Cancelled.";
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
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content-script.js"] });
    const extracted = await new Promise<PageExtractionResult>((resolve, reject) => {
      chrome.tabs.sendMessage(tab.id!, { type: "EXTRACT_PAGE" }, (res) => {
        if (res?.payload) resolve(res.payload);
        else reject(new Error("Page extraction failed."));
      });
    });
    const saved = await new Promise<{ ok: boolean; data?: any; error?: string }>((resolve) => {
      chrome.runtime.sendMessage(
        { type: "SAVE_CONTEXT", payload: { extraction: extracted, tabId: tab.id } },
        resolve
      );
    });
    if (!saved.ok || !saved.data) throw new Error(saved.error || "Failed to save context.");
    prepStatus.textContent = saved.data.has_jd
      ? `Saved JD context for "${saved.data.job_title || "Role"}". Navigate to the application form and click Analyze & Prepare.`
      : "No JD found on this page to save.";
  } catch (err) {
    prepError.textContent = err instanceof Error ? err.message : "Context save error";
  }
});

async function extractActiveTab(): Promise<{ tabId: number; extracted: PageExtractionResult }> {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) throw new Error("No active tab.");
  if (tab.url && /^(chrome|edge|about):/i.test(tab.url)) {
    throw new Error("Cannot scan browser internal pages. Open a job posting tab.");
  }
  await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    files: ["content-script.js"],
  });
  const extracted = await new Promise<PageExtractionResult>((resolve, reject) => {
    chrome.tabs.sendMessage(tab.id!, { type: "EXTRACT_PAGE" }, (res) => {
      if (res?.payload) resolve(res.payload);
      else reject(new Error("Page extraction failed."));
    });
  });
  lastExtraction = extracted;
  if (extracted.job.job_description) {
    manualJdInput.value = extracted.job.job_description;
  }
  const conf = Math.round(extracted.job.extraction_confidence * 100);
  const comp = Math.round(extracted.job.completeness_score * 100);
  jdDetailsEl.innerHTML = `<div>Source: <strong>${extracted.job.extraction_source}</strong> · JD: <strong>${extracted.job.jd_status}</strong> · Confidence: <strong>${conf}%</strong> · Completeness: <strong>${comp}%</strong></div>`;
  return { tabId: tab.id, extracted };
}

async function runPreparation(extracted: PageExtractionResult, tabId: number) {
  if (extracted.job.job_description.trim().length >= 50) {
    await new Promise((resolve) => {
      chrome.runtime.sendMessage(
        { type: "SAVE_CONTEXT", payload: { extraction: extracted, tabId } },
        resolve
      );
    });
  }

  prepStatus.textContent = "Starting preparation...";
  const idempotencyKey = crypto.randomUUID();
  const prepRes = await new Promise<{ ok: boolean; data?: { preparation_id: string }; error?: string }>(
    (resolve) => {
      chrome.runtime.sendMessage(
        {
          type: "PREPARE_APPLICATION",
          payload: { extraction: extracted, idempotencyKey, tabId },
        },
        resolve
      );
    }
  );
  if (!prepRes.ok || !prepRes.data) throw new Error(prepRes.error || "Preparation failed");

  const prepId = prepRes.data.preparation_id;
  currentPrepId = prepId;
  let completed = false;
  let lastStatus = "CREATED";
  for (let i = 0; i < 120; i++) {
    if (cancelRequested) {
      completed = true;
      break;
    }
    await new Promise((r) => setTimeout(r, 1000));
    const statusRes = await new Promise<{ ok: boolean; data?: any; error?: string }>((resolve) => {
      chrome.runtime.sendMessage(
        { type: "GET_PREPARATION", payload: { preparationId: prepId } },
        resolve
      );
    });
    if (!statusRes.ok || !statusRes.data) throw new Error(statusRes.error || "Polling error");
    const st = statusRes.data.status as string;
    lastStatus = st;
    prepStatus.textContent = `Status: ${st}`;
    if (st === "READY_TO_AUTOFILL") {
      renderPreview(statusRes.data);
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
}

retryExtractBtn.addEventListener("click", async () => {
  prepError.textContent = "";
  prepStatus.textContent = "Retrying extraction...";
  try {
    const { extracted } = await extractActiveTab();
    prepStatus.textContent = `Extracted (${extracted.job.jd_status}) via ${extracted.job.extraction_source}.`;
  } catch (err) {
    prepError.textContent = err instanceof Error ? err.message : "Retry extraction error";
  }
});

toggleJdBtn.addEventListener("click", () => {
  manualJdBox.style.display = manualJdBox.style.display === "none" ? "block" : "none";
});

prepareManualJdBtn.addEventListener("click", async () => {
  prepError.textContent = "";
  const manualText = manualJdInput.value.trim();
  if (manualText.length < 35) {
    prepError.textContent = "Please paste a valid job description (at least 35 characters).";
    return;
  }
  cancelRequested = false;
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
    prepError.textContent = err instanceof Error ? err.message : "Manual JD preparation error";
  } finally {
    prepareBtn.disabled = false;
    cancelBtn.style.display = "none";
  }
});

prepareBtn.addEventListener("click", async () => {
  prepError.textContent = "";
  cancelRequested = false;
  prepareBtn.disabled = true;
  cancelBtn.style.display = "block";
  prepStatus.textContent = "Extracting page...";

  try {
    const { tabId, extracted } = await extractActiveTab();
    await runPreparation(extracted, tabId);
  } catch (err) {
    prepError.textContent = err instanceof Error ? err.message : "Preparation error";
  } finally {
    prepareBtn.disabled = false;
    cancelBtn.style.display = "none";
  }
});

autofillBtn.addEventListener("click", async () => {
  if (!currentPrepId) return;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) return;

  const approved: ApprovedFieldMapping[] = [];
  const needsInput: string[] = [];

  for (const m of currentMappings) {
    if (m.status === "NEEDS_USER_INPUT") {
      needsInput.push(m.field_id);
      continue;
    }
    if (m.status !== "READY") continue;

    const inputEl = mappingsList.querySelector<HTMLInputElement>(
      `input[data-field-id="${m.field_id}"]`
    );
    const skipEl = mappingsList.querySelector<HTMLInputElement>(
      `input[data-skip-id="${m.field_id}"]`
    );
    approved.push({
      field_id: m.field_id,
      value: inputEl?.value ?? m.proposed_value,
      skip: Boolean(skipEl?.checked),
    });
  }

  chrome.tabs.sendMessage(
    tab.id,
    {
      type: "PERFORM_AUTOFILL",
      payload: { mappings: approved, needsUserInputIds: needsInput },
    },
    (res) => {
      const report = res?.payload as AutofillReport | undefined;
      if (!report) return;
      autofillReportEl.textContent = `Filled: ${report.filled.length}, Skipped: ${report.skipped.length}, Failed: ${report.failed.length}, Needs input: ${report.needs_user_input.length}. Resume: ${report.resume_attachment}. Submitted: ${report.submission_performed}.`;
      chrome.runtime.sendMessage({
        type: "REPORT_AUTOFILL",
        payload: { preparationId: currentPrepId, report },
      });
    }
  );
});

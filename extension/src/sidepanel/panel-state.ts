import type { PageExtractionResult } from "../shared/schemas";

export interface MappingPreview {
  field_id: string;
  control_type?: string;
  label?: string;
  label_evidence?: string;
  placeholder?: string;
  name?: string;
  dom_id?: string;
  section_heading?: string;
  nearby_text?: string;
  semantic_field?: string;
  normalized_key?: string;
  candidate_field: string;
  proposed_value: string;
  confidence?: number;
  confidence_label?: string;
  status: string;
  mapping_status?: "MAPPED" | "NEEDS_REVIEW" | "UNMAPPED" | "UNSUPPORTED";
  mapping_source?: string;
  provenance?: "VERIFIED" | "INFERRED" | "POLICY_BLOCKED" | "UNMAPPED";
  source_fact_ids?: string[];
  reason: string;
}

export interface PreparationPayload {
  preparation_id: string;
  status?: string;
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
  cover_letter?: {
    text: string;
    has_pdf: boolean;
    generated_reason?: string;
  } | null;
  field_mappings: MappingPreview[];
  error_message?: string;
}

export interface FieldEditState {
  value?: string;
  skip?: boolean;
  manualAssign?: string;
}

export interface TabPanelState {
  tabId: number;
  lastUrl: string;
  lastTitle: string;
  lastExtraction: PageExtractionResult | null;
  manualJdText: string;
  manualJdOpen: boolean;
  includeCoverLetter: boolean;
  currentPrepId: string | null;
  isPreparing: boolean;
  prepStatusText: string;
  prepErrorText: string;
  preparation: PreparationPayload | null;
  fieldEdits: Record<string, FieldEditState>;
  autofillReportText: string;
  stepHistory?: Array<{ url: string; fieldCount: number; timestamp: number }>;
  updatedAt: number;
}

export const PANEL_STATE_PREFIX = "jobpilot_panel_state_";
const DEFAULT_PREP_STATUS = "Open a job posting or application form and click below.";

export interface StorageAreaLike {
  get(keys: string | string[]): Promise<Record<string, unknown>>;
  set(items: Record<string, unknown>): Promise<void>;
  remove(keys: string | string[]): Promise<void>;
}

function defaultStorage(): StorageAreaLike | null {
  if (typeof chrome !== "undefined" && chrome.storage?.local) {
    return chrome.storage.local;
  }
  return null;
}

export function panelStateKey(tabId: number): string {
  return `${PANEL_STATE_PREFIX}${tabId}`;
}

export function createEmptyTabState(tabId: number, url = "", title = ""): TabPanelState {
  return {
    tabId,
    lastUrl: url,
    lastTitle: title,
    lastExtraction: null,
    manualJdText: "",
    manualJdOpen: false,
    includeCoverLetter: false,
    currentPrepId: null,
    isPreparing: false,
    prepStatusText: DEFAULT_PREP_STATUS,
    prepErrorText: "",
    preparation: null,
    fieldEdits: {},
    autofillReportText: "",
    updatedAt: Date.now(),
  };
}

export async function loadTabPanelState(
  tabId: number,
  storage: StorageAreaLike | null = defaultStorage()
): Promise<TabPanelState | null> {
  if (!storage) return null;
  const key = panelStateKey(tabId);
  const res = await storage.get(key);
  const raw = res[key] as TabPanelState | undefined;
  if (!raw || typeof raw !== "object") return null;
  return {
    ...createEmptyTabState(tabId, raw.lastUrl ?? "", raw.lastTitle ?? ""),
    ...raw,
    tabId,
    fieldEdits: raw.fieldEdits ?? {},
  };
}

export async function saveTabPanelState(
  state: TabPanelState,
  storage: StorageAreaLike | null = defaultStorage()
): Promise<void> {
  if (!storage) return;
  await storage.set({
    [panelStateKey(state.tabId)]: {
      ...state,
      updatedAt: Date.now(),
    },
  });
}

export async function removeTabPanelState(
  tabId: number,
  storage: StorageAreaLike | null = defaultStorage()
): Promise<void> {
  if (!storage) return;
  await storage.remove(panelStateKey(tabId));
}

/**
 * Merges a newly scanned PageExtractionResult (e.g. from SPA navigation,
 * page reload, or retry extraction) into an existing TabPanelState without
 * discarding prior JD context, preparation results, or user field edits.
 */
export function mergeExtractionIntoTabState(
  prev: TabPanelState,
  extraction: PageExtractionResult
): TabPanelState {
  const prevHasJd =
    Boolean(prev.lastExtraction?.job.job_description) &&
    prev.lastExtraction?.job.jd_status !== "NOT_FOUND";
  const nextHasJd =
    Boolean(extraction.job.job_description) && extraction.job.jd_status !== "NOT_FOUND";

  const mergedJob =
    !nextHasJd && prevHasJd && prev.lastExtraction
      ? {
          ...prev.lastExtraction.job,
          page_url: extraction.job.page_url || prev.lastExtraction.job.page_url,
          page_title: extraction.job.page_title || prev.lastExtraction.job.page_title,
        }
      : extraction.job;

  const mergedExtraction: PageExtractionResult = {
    job: mergedJob,
    fields: extraction.fields,
    warnings: extraction.warnings,
  };

  const nextManualJd =
    prev.manualJdText.trim().length > 0
      ? prev.manualJdText
      : mergedJob.job_description || "";

  const prevSteps = prev.stepHistory ?? [];
  const lastStep = prevSteps[prevSteps.length - 1];
  const currentUrl = extraction.job.page_url || prev.lastUrl;
  const shouldRecordStep =
    extraction.fields.length > 0 &&
    (!lastStep ||
      lastStep.url !== currentUrl ||
      lastStep.fieldCount !== extraction.fields.length);
  const nextStepHistory = shouldRecordStep
    ? [
        ...prevSteps.slice(-19),
        { url: currentUrl, fieldCount: extraction.fields.length, timestamp: Date.now() },
      ]
    : prevSteps;

  return {
    ...prev,
    lastUrl: currentUrl,
    lastTitle: extraction.job.page_title || prev.lastTitle,
    lastExtraction: mergedExtraction,
    manualJdText: nextManualJd,
    stepHistory: nextStepHistory,
    updatedAt: Date.now(),
  };
}

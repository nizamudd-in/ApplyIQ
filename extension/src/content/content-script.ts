import { isExtensionMessage } from "../shared/messages";
import type { PageExtractionResult } from "../shared/schemas";
import { performAutofillAsync, undoLastAutofill } from "./autofill-engine";
import { detectFormFields } from "./form-detector";
import { extractJobFromDocument } from "./page-extractor";

function tryExpandCollapsedJd(doc: Document): void {
  const expanders = Array.from(
    doc.querySelectorAll(
      'button[aria-expanded="false"], button.show-more-less-html__button, button[data-tracking-control-name*="show-more"]'
    )
  );
  for (const btn of expanders.slice(0, 2)) {
    const label = (btn.textContent || "").toLowerCase();
    if (/show more|read more|see more|full description/i.test(label)) {
      try {
        (btn as HTMLElement).click();
      } catch {
        // ignore click errors
      }
    }
  }
}

export function scanCurrentPage(
  doc: Document = document,
  url: string = window.location.href
): PageExtractionResult {
  tryExpandCollapsedJd(doc);
  const job = extractJobFromDocument(doc, url);
  const fields = detectFormFields(doc, url);
  const warnings: string[] = [];

  if (job.jd_status === "NOT_FOUND") {
    warnings.push("Full job description was not detected on this page.");
  } else if (job.jd_status === "PARTIAL") {
    warnings.push("Only a partial job description was detected; you can review or paste the full JD.");
  } else if (job.jd_status === "LOW_CONFIDENCE") {
    warnings.push("Extracted page text has low JD confidence; verify before preparing.");
  }

  if (fields.some((f) => f.is_file_input)) {
    warnings.push("Resume file input detected; manual file attachment will be required.");
  }

  return { job, fields, warnings };
}

const RELEVANT_MUTATION_SELECTOR =
  "form, input, textarea, select, [role='radiogroup'], [role='list'], [role='combobox'], [role='listbox'], [contenteditable='true'], lyte-dropdown, spl-input, spl-textarea, main, article, [data-automation-id], [data-qa], [class*='description']";

function hasRelevantDomMutation(mutations: MutationRecord[]): boolean {
  if (mutations.length > 12) return true;
  for (const m of mutations) {
    if (m.type !== "childList") continue;
    for (const nodeList of [m.addedNodes, m.removedNodes]) {
      for (const n of Array.from(nodeList)) {
        if (n.nodeType !== 1) continue;
        const el = n as Element;
        if (el.matches?.(RELEVANT_MUTATION_SELECTOR) || el.querySelector?.(RELEVANT_MUTATION_SELECTOR)) {
          return true;
        }
      }
    }
  }
  return false;
}

export function attachSpaAndMutationObserver(
  onUpdate: (result: PageExtractionResult) => void
): () => void {
  let timer: ReturnType<typeof setTimeout> | null = null;
  let lastUrl = window.location.href;
  let lastFieldCount = detectFormFields(document).length;
  let lastJdLen = 0;

  const scheduleScan = (force = false) => {
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      const currentUrl = window.location.href;
      const currentFields = detectFormFields(document).length;
      const scanned = scanCurrentPage(document, currentUrl);
      const jdLen = scanned.job.job_description.length;
      if (
        force ||
        currentUrl !== lastUrl ||
        currentFields !== lastFieldCount ||
        Math.abs(jdLen - lastJdLen) > 80
      ) {
        lastUrl = currentUrl;
        lastFieldCount = currentFields;
        lastJdLen = jdLen;
        onUpdate(scanned);
      }
    }, 300);
  };

  const origPush = history.pushState.bind(history);
  const origReplace = history.replaceState.bind(history);
  history.pushState = (...args) => {
    origPush(...args);
    scheduleScan(true);
  };
  history.replaceState = (...args) => {
    origReplace(...args);
    scheduleScan(true);
  };

  const onNav = () => scheduleScan(true);
  window.addEventListener("popstate", onNav);
  window.addEventListener("hashchange", onNav);

  const observer = new MutationObserver((mutations) => {
    if (hasRelevantDomMutation(mutations)) {
      scheduleScan(false);
    }
  });
  if (document.body) {
    observer.observe(document.body, { childList: true, subtree: true });
  }

  return () => {
    if (timer) clearTimeout(timer);
    history.pushState = origPush;
    history.replaceState = origReplace;
    window.removeEventListener("popstate", onNav);
    window.removeEventListener("hashchange", onNav);
    observer.disconnect();
  };
}

const w = window as unknown as {
  __jobpilotListenerRegistered?: boolean;
  __jobpilotLatestScan?: PageExtractionResult;
  __jobpilotLastAutoSavedUrl?: string;
};

function maybeAutoSaveJd(res: PageExtractionResult): void {
  if (
    typeof chrome === "undefined" ||
    !chrome.runtime?.sendMessage ||
    (res.job.jd_status !== "EXTRACTED" && res.job.jd_status !== "PARTIAL")
  ) {
    return;
  }
  if (w.__jobpilotLastAutoSavedUrl === res.job.page_url && res.job.job_description.length < 150) {
    return;
  }
  w.__jobpilotLastAutoSavedUrl = res.job.page_url;
  try {
    chrome.runtime.sendMessage({
      type: "AUTO_SAVE_JD_CONTEXT",
      payload: { extraction: res },
    });
  } catch {
    // ignore background wake errors
  }
}

if (!w.__jobpilotListenerRegistered && typeof chrome !== "undefined" && chrome.runtime?.onMessage) {
  w.__jobpilotListenerRegistered = true;
  // Initial scan on load so JD pages are auto-saved before clicking Apply
  const initial = scanCurrentPage();
  w.__jobpilotLatestScan = initial;
  maybeAutoSaveJd(initial);

  attachSpaAndMutationObserver((res) => {
    w.__jobpilotLatestScan = res;
    maybeAutoSaveJd(res);
  });

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (!isExtensionMessage(message)) return false;

    if (message.type === "EXTRACT_PAGE") {
      const result = scanCurrentPage();
      w.__jobpilotLatestScan = result;
      maybeAutoSaveJd(result);
      sendResponse({ type: "PAGE_EXTRACTED", payload: result });
      return true;
    }

    if (message.type === "PERFORM_AUTOFILL") {
      performAutofillAsync(
        document,
        message.payload.mappings,
        message.payload.needsUserInputIds
      ).then((report) => {
        sendResponse({ type: "AUTOFILL_DONE", payload: report });
      });
      return true;
    }

    if (message.type === "UNDO_AUTOFILL") {
      const undoReport = undoLastAutofill(document);
      sendResponse({ type: "UNDO_DONE", payload: undoReport });
      return true;
    }
    return false;
  });
}

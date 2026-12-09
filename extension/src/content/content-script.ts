import { isExtensionMessage } from "../shared/messages";
import type { PageExtractionResult } from "../shared/schemas";
import { performAutofill } from "./autofill-engine";
import { detectFormFields } from "./form-detector";
import { extractJobFromDocument } from "./page-extractor";

export function scanCurrentPage(
  doc: Document = document,
  url: string = window.location.href
): PageExtractionResult {
  const job = extractJobFromDocument(doc, url);
  const fields = detectFormFields(doc, url);
  const warnings: string[] = [];

  if (!job.job_description) {
    warnings.push("Full job description was not detected on this page.");
  }
  if (fields.some((f) => f.is_file_input)) {
    warnings.push("Resume file input detected; manual file attachment will be required.");
  }

  return { job, fields, warnings };
}

export function attachSpaAndMutationObserver(
  onUpdate: (result: PageExtractionResult) => void
): () => void {
  let timer: ReturnType<typeof setTimeout> | null = null;
  let lastUrl = window.location.href;
  let lastFieldCount = detectFormFields(document).length;

  const scheduleScan = (force = false) => {
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      const currentUrl = window.location.href;
      const currentFields = detectFormFields(document).length;
      if (force || currentUrl !== lastUrl || currentFields !== lastFieldCount) {
        lastUrl = currentUrl;
        lastFieldCount = currentFields;
        onUpdate(scanCurrentPage(document, currentUrl));
      }
    }, 250);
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

  const observer = new MutationObserver(() => scheduleScan(false));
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
};
if (!w.__jobpilotListenerRegistered && typeof chrome !== "undefined" && chrome.runtime?.onMessage) {
  w.__jobpilotListenerRegistered = true;
  attachSpaAndMutationObserver((res) => {
    w.__jobpilotLatestScan = res;
  });
  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (!isExtensionMessage(message)) return false;

    if (message.type === "EXTRACT_PAGE") {
      const result = scanCurrentPage();
      w.__jobpilotLatestScan = result;
      sendResponse({ type: "PAGE_EXTRACTED", payload: result });
      return true;
    }

    if (message.type === "PERFORM_AUTOFILL") {
      const report = performAutofill(
        document,
        message.payload.mappings,
        message.payload.needsUserInputIds
      );
      sendResponse({ type: "AUTOFILL_DONE", payload: report });
      return true;
    }
    return false;
  });
}

import type { ExtractedJobContent } from "../../shared/schemas";

export interface PlatformAdapter {
  name: string;
  matches(url: string, doc: Document): boolean;
  extractJob(doc: Document, url: string): Partial<ExtractedJobContent> | null;
  extractFieldLabel?(el: HTMLElement, doc: Document): string | null;
}

const zohoRecruitAdapter: PlatformAdapter = {
  name: "zoho_recruit",
  matches: (url, doc) =>
    /zohorecruit|recruit\.zoho/i.test(url) ||
    doc.querySelector('[id^="rec-form_"], .rec-form-row, lyte-input, [data-zcqa]') !== null,
  extractJob: (doc) => {
    const title =
      doc.querySelector(".cw-job-title, .rec-job-title, h1")?.textContent?.trim() || "";
    const company =
      doc.querySelector(".cw-company-name, .rec-company-name")?.textContent?.trim() || "";
    const description =
      doc.querySelector(".cw-job-desc, #job_description, .rec-job-desc")?.textContent?.trim() || "";
    if (!title && !description) return null;
    return {
      job_title: title,
      company_name: company,
      job_description: description,
      extraction_source: "platform_adapter",
    };
  },
  extractFieldLabel: (el) => {
    const row = el.closest(
      ".rec-form-row, .rec-field-row, .cw-field-row, .lyteField, [class*='field']"
    );
    if (!row) return null;
    const lbl = row.querySelector(
      "label, .rec-label, .cw-label, .lyteFieldLabel, [class*='label']"
    );
    const text = lbl?.textContent?.replace(/\*/g, "").trim();
    return text || null;
  },
};

const greenhouseAdapter: PlatformAdapter = {
  name: "greenhouse",
  matches: (url) => /greenhouse\.io/i.test(url),
  extractJob: (doc) => {
    const title = doc.querySelector(".app-title, h1")?.textContent?.trim() || "";
    const company = doc.querySelector(".company-name")?.textContent?.trim() || "";
    const location = doc.querySelector(".location")?.textContent?.trim() || "";
    const description = doc.querySelector("#content, .content")?.textContent?.trim() || "";
    if (!title && !description) return null;
    return {
      job_title: title,
      company_name: company.replace(/^at\s+/i, ""),
      location,
      job_description: description,
      extraction_source: "platform_adapter",
    };
  },
};

const leverAdapter: PlatformAdapter = {
  name: "lever",
  matches: (url) => /lever\.co/i.test(url),
  extractJob: (doc) => {
    const title = doc.querySelector(".posting-headline h2")?.textContent?.trim() || "";
    const location =
      doc.querySelector(".posting-categories .location")?.textContent?.trim() || "";
    const description =
      doc.querySelector(".section-wrapper .content, [data-qa='job-description']")?.textContent?.trim() ||
      "";
    if (!title && !description) return null;
    return {
      job_title: title,
      location,
      job_description: description,
      extraction_source: "platform_adapter",
    };
  },
};

const ADAPTERS: PlatformAdapter[] = [zohoRecruitAdapter, greenhouseAdapter, leverAdapter];

export function findMatchingAdapter(url: string, doc: Document): PlatformAdapter | null {
  return ADAPTERS.find((a) => a.matches(url, doc)) ?? null;
}

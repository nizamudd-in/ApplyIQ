import type { ExtractedJobContent } from "../../shared/schemas";

export interface PlatformAdapter {
  name: string;
  preferAdapterOverJsonLd?: boolean;
  matches(url: string, doc: Document): boolean;
  extractJob(doc: Document, url: string): Partial<ExtractedJobContent> | null;
  extractFieldLabel?(el: HTMLElement, doc: Document): string | null;
}

function cleanText(el: Element | null | undefined): string {
  if (!el) return "";
  return (el.textContent || "").replace(/\s+/g, " ").trim();
}

function cleanBlockText(el: Element | null | undefined): string {
  if (!el) return "";
  const clone = el.cloneNode(true) as Element;
  clone.querySelectorAll("script, style, noscript, form, nav, footer").forEach((n) => n.remove());
  return (clone.textContent || "").replace(/\s+/g, " ").trim();
}

function queryFirstText(doc: Document, selectors: string[]): { text: string; selector: string } {
  for (const sel of selectors) {
    const el = doc.querySelector(sel);
    const txt = cleanText(el);
    if (txt) return { text: txt, selector: sel };
  }
  return { text: "", selector: "" };
}

function queryFirstBlock(doc: Document, selectors: string[]): { text: string; selector: string } {
  for (const sel of selectors) {
    const el = doc.querySelector(sel);
    const txt = cleanBlockText(el);
    if (txt.length >= 20) return { text: txt, selector: sel };
  }
  return { text: "", selector: "" };
}

const zohoRecruitAdapter: PlatformAdapter = {
  name: "zoho_recruit",
  matches: (url, doc) =>
    /zohorecruit|recruit\.zoho/i.test(url) ||
    doc.querySelector('[id^="rec-form_"], .rec-form-row, lyte-input, [data-zcqa]') !== null,
  extractJob: (doc) => {
    const title = queryFirstText(doc, [".cw-job-title", ".rec-job-title", "h1"]);
    const company = queryFirstText(doc, [".cw-company-name", ".rec-company-name", ".cw-org-name"]);
    const location = queryFirstText(doc, [".cw-job-location", ".rec-job-location"]);
    const desc = queryFirstBlock(doc, [
      ".cw-job-desc",
      "#job_description",
      ".rec-job-desc",
      ".cw-job-details",
    ]);
    if (!title.text && !desc.text) return null;
    return {
      job_title: title.text,
      company_name: company.text,
      location: location.text,
      job_description: desc.text,
      extraction_source: "platform_adapter",
      extraction_strategy: "adapter:zoho_recruit",
    };
  },
  extractFieldLabel: (el) => {
    const row = el.closest(
      ".rec-form-row, .rec-field-row, .cw-field-row, .lyteField, .zc-form-row, crux-text-component, crux-picklist-component, [class*='field-row'], [class*='form-row'], [class*='field']"
    );
    if (!row) return null;
    const candidates = Array.from(
      row.querySelectorAll<HTMLElement>(
        "label, .rec-label, .cw-label, .lyteFieldLabel, crux-label-component, [class*='label']"
      )
    );
    for (const lbl of candidates) {
      if (lbl.contains(el) || lbl.closest("lyte-dropdown, lyte-drop-box, button")) continue;
      const text = lbl.textContent?.replace(/\*/g, "").replace(/\s+/g, " ").trim();
      if (text && !/^(-?\s*none\s*-?|clear|\(\+\d+\)|[₹$€£¥]+)$/i.test(text)) {
        return text;
      }
    }
    return null;
  },
};

const greenhouseAdapter: PlatformAdapter = {
  name: "greenhouse",
  matches: (url, doc) =>
    /greenhouse\.io/i.test(url) || doc.querySelector("#grnhse_app, .app-title") !== null,
  extractJob: (doc) => {
    const title = queryFirstText(doc, [".app-title", "h1.job__title", "h1"]);
    const company = queryFirstText(doc, [".company-name", ".job__company"]);
    const location = queryFirstText(doc, [".location", ".job__location"]);
    const desc = queryFirstBlock(doc, [
      "#content .body",
      "#content",
      ".job__description",
      ".content",
    ]);
    const applyHref =
      (doc.querySelector("a[href*='#app'], a.apply-button, a[data-mapped='apply']") as HTMLAnchorElement | null)
        ?.href || "";
    if (!title.text && !desc.text) return null;
    return {
      job_title: title.text,
      company_name: company.text.replace(/^at\s+/i, "").trim(),
      location: location.text,
      job_description: desc.text,
      application_url: applyHref,
      extraction_source: "platform_adapter",
      extraction_strategy: "adapter:greenhouse",
    };
  },
  extractFieldLabel: (el) => {
    const row = el.closest(".field, .select-shell, .input-wrapper, [class*='field-entry']");
    if (!row) return null;
    const lbl = row.querySelector("label, div.label, [class*='label']");
    if (!lbl || lbl.contains(el)) return null;
    const text = lbl.textContent
      ?.replace(/\bj\s*a\s*f\b/gi, "")
      .replace(/\*/g, "")
      .replace(/\s+/g, " ")
      .trim();
    return text || null;
  },
};

const leverAdapter: PlatformAdapter = {
  name: "lever",
  matches: (url, doc) =>
    /lever\.co/i.test(url) || doc.querySelector(".posting-headline, [data-qa='job-description']") !== null,
  extractJob: (doc) => {
    const title = queryFirstText(doc, [".posting-headline h2", ".posting-headline h1", "h1"]);
    const company = queryFirstText(doc, [".main-header-logo img[alt]", ".posting-headline .company"]);
    const location = queryFirstText(doc, [".posting-categories .location", ".sort-by-location"]);
    const empType = queryFirstText(doc, [".posting-categories .commitment"]);
    const workMode = queryFirstText(doc, [".posting-categories .workplaceTypes"]);
    const desc = queryFirstBlock(doc, [
      "[data-qa='job-description']",
      ".section-wrapper.page-full-width",
      ".section-wrapper .content",
    ]);
    const applyHref =
      (doc.querySelector("a.postings-btn[href*='/apply']") as HTMLAnchorElement | null)?.href || "";
    if (!title.text && !desc.text) return null;
    return {
      job_title: title.text,
      company_name: company.text,
      location: location.text,
      employment_type: empType.text,
      work_mode: workMode.text,
      job_description: desc.text,
      application_url: applyHref,
      extraction_source: "platform_adapter",
      extraction_strategy: "adapter:lever",
    };
  },
  extractFieldLabel: (el) => {
    const row = el.closest(".application-question, .application-field");
    if (!row) return null;
    const lbl = row.querySelector(".application-label, .text, label");
    if (!lbl || lbl.contains(el)) return null;
    const text = lbl.textContent?.replace(/\*/g, "").replace(/\s+/g, " ").trim();
    return text || null;
  },
};

const workdayAdapter: PlatformAdapter = {
  name: "workday",
  preferAdapterOverJsonLd: true,
  matches: (url, doc) =>
    /myworkdayjobs\.com|workday\.com/i.test(url) ||
    doc.querySelector('[data-automation-id="jobPostingDescription"], [data-automation-id="jobPostingHeader"]') !== null,
  extractJob: (doc) => {
    const title = queryFirstText(doc, [
      '[data-automation-id="jobPostingHeader"]',
      '[data-automation-id="jobTitle"]',
      "h2[data-automation-id]",
      "h1",
    ]);
    const company = queryFirstText(doc, [
      '[data-automation-id="companyName"]',
      'meta[property="og:site_name"]',
    ]);
    const location = queryFirstText(doc, [
      '[data-automation-id="locations"]',
      '[data-automation-id="location"]',
    ]);
    const empType = queryFirstText(doc, ['[data-automation-id="time"]']);
    const desc = queryFirstBlock(doc, [
      '[data-automation-id="jobPostingDescription"]',
      '[data-automation-id="jobDescription"]',
    ]);
    if (!title.text && !desc.text) return null;
    return {
      job_title: title.text,
      company_name: company.text,
      location: location.text,
      employment_type: empType.text,
      job_description: desc.text,
      extraction_source: "platform_adapter",
      extraction_strategy: "adapter:workday",
    };
  },
  extractFieldLabel: (el) => {
    if (el.getAttribute("data-automation-id") === "file-upload-input-ref") {
      const uploadWrap = el.closest('[data-automation-id="attachments-FileUpload"]');
      const selectBtnId =
        uploadWrap?.querySelector('button[data-automation-id="select-files"]')?.getAttribute("id") ||
        "";
      if (/^resumeAttachments/i.test(selectBtnId)) return "Resume/CV";
      if (/^certification-/i.test(selectBtnId)) return "Certification Attachment";
    }
    const row = el.closest('[data-automation-id^="formField"], [data-automation-id*="field"]');
    if (!row) return null;
    const lbl = row.querySelector('label, [data-automation-id*="label"], [class*="label"]');
    const text = lbl?.textContent?.replace(/\*/g, "").trim();
    return text || null;
  },
};

const linkedinAdapter: PlatformAdapter = {
  name: "linkedin",
  preferAdapterOverJsonLd: true,
  matches: (url, doc) =>
    /linkedin\.com\/jobs/i.test(url) ||
    doc.querySelector(".jobs-description__content, .job-details-jobs-unified-top-card__job-title") !== null,
  extractJob: (doc) => {
    const title = queryFirstText(doc, [
      ".job-details-jobs-unified-top-card__job-title",
      ".top-card-layout__title",
      "h1.t-24",
      "h1",
    ]);
    const company = queryFirstText(doc, [
      ".job-details-jobs-unified-top-card__company-name a",
      ".job-details-jobs-unified-top-card__company-name",
      ".topcard__org-name-link",
    ]);
    const location = queryFirstText(doc, [
      ".job-details-jobs-unified-top-card__primary-description-container .tvm__text",
      ".topcard__flavor--bullet",
    ]);
    const desc = queryFirstBlock(doc, [
      ".jobs-description__content",
      ".jobs-description-content__text",
      ".show-more-less-html__markup",
      "#job-details",
    ]);
    if (!title.text && !desc.text) return null;
    return {
      job_title: title.text,
      company_name: company.text,
      location: location.text,
      job_description: desc.text,
      extraction_source: "platform_adapter",
      extraction_strategy: "adapter:linkedin",
    };
  },
};

const naukriAdapter: PlatformAdapter = {
  name: "naukri",
  matches: (url, doc) =>
    /naukri\.com/i.test(url) ||
    doc.querySelector('[class*="styles_JDC__"], [class*="styles_jd-header-title"]') !== null,
  extractJob: (doc) => {
    const title = queryFirstText(doc, [
      '[class*="styles_jd-header-title"]',
      "h1.jd-header-title",
      "h1",
    ]);
    const company = queryFirstText(doc, [
      '[class*="styles_jd-header-comp-name"] a',
      '[class*="styles_jd-header-comp-name"]',
      ".jd-header-comp-name a",
    ]);
    const location = queryFirstText(doc, [
      '[class*="styles_jhc__loc"]',
      ".loc a",
      ".location",
    ]);
    const exp = queryFirstText(doc, ['[class*="styles_jhc__exp"]', ".exp"]);
    const salary = queryFirstText(doc, ['[class*="styles_jhc__salary"]', ".salary"]);
    const desc = queryFirstBlock(doc, [
      '[class*="styles_JDC__dang-inner-html"]',
      '[class*="styles_job-desc-container"]',
      ".job-desc",
    ]);
    if (!title.text && !desc.text) return null;
    return {
      job_title: title.text,
      company_name: company.text,
      location: location.text,
      experience_requirements: exp.text,
      salary: salary.text,
      job_description: desc.text,
      extraction_source: "platform_adapter",
      extraction_strategy: "adapter:naukri",
    };
  },
};

const indeedAdapter: PlatformAdapter = {
  name: "indeed",
  matches: (url, doc) =>
    /indeed\.com|indeed\.co/i.test(url) || doc.querySelector("#jobDescriptionText") !== null,
  extractJob: (doc) => {
    const title = queryFirstText(doc, [
      '[data-testid="jobsearch-JobInfoHeader-title"]',
      ".jobsearch-JobInfoHeader-title",
      "h1",
    ]);
    const company = queryFirstText(doc, [
      '[data-testid="inlineHeader-companyName"] a',
      '[data-testid="inlineHeader-companyName"]',
      ".jobsearch-InlineCompanyRating a",
    ]);
    const location = queryFirstText(doc, [
      '[data-testid="inlineHeader-companyLocation"]',
      '[data-testid="job-location"]',
    ]);
    const salary = queryFirstText(doc, [
      "#salaryInfoAndJobType",
      '[data-testid="attribute_snippet_testid"]',
    ]);
    const desc = queryFirstBlock(doc, ["#jobDescriptionText", ".jobsearch-jobDescriptionText"]);
    if (!title.text && !desc.text) return null;
    return {
      job_title: title.text,
      company_name: company.text,
      location: location.text,
      salary: salary.text,
      job_description: desc.text,
      extraction_source: "platform_adapter",
      extraction_strategy: "adapter:indeed",
    };
  },
};

const genericAtsAdapter: PlatformAdapter = {
  name: "generic_ats",
  matches: (url) =>
    /ashbyhq\.com|workable\.com|smartrecruiters\.com|bamboohr\.com|icims\.com/i.test(url),
  extractJob: (doc) => {
    const title = queryFirstText(doc, ["h1", "[data-ui='job-title']", ".job-title"]);
    const company = queryFirstText(doc, ["[data-ui='company-name']", ".company-name"]);
    const location = queryFirstText(doc, ["[data-ui='job-location']", ".location"]);
    const desc = queryFirstBlock(doc, [
      "[data-ui='job-description']",
      ".job-description",
      ".ashby-job-posting-description",
      "[itemprop='description']",
      "main",
    ]);
    if (!title.text && !desc.text) return null;
    return {
      job_title: title.text,
      company_name: company.text,
      location: location.text,
      job_description: desc.text,
      extraction_source: "platform_adapter",
      extraction_strategy: "adapter:generic_ats",
    };
  },
};

const ashbyAdapter: PlatformAdapter = {
  name: "ashby",
  matches: (url, doc) =>
    /ashbyhq\.com/i.test(url) ||
    doc.querySelector("[data-ashby-root], .ashby-application-form") !== null,
  extractJob: (doc) => {
    const title = queryFirstText(doc, ["h1.ashby-job-posting-heading", "h1"]);
    const desc = queryFirstBlock(doc, [".ashby-job-posting-brief", "[role='tabpanel']", "main"]);
    if (!title.text && !desc.text) return null;
    return {
      job_title: title.text,
      job_description: desc.text,
      extraction_source: "platform_adapter",
      extraction_strategy: "adapter:ashby",
    };
  },
  extractFieldLabel: (el) => {
    const row = el.closest(
      ".ashby-application-form-field-entry, [class*='repeatableEducationEntry'], [class*='repeatableWorkEntry']"
    );
    if (!row) return null;
    const lbl = row.querySelector("label, .ashby-application-form-question-title");
    if (!lbl || lbl.contains(el)) return null;
    const text = lbl.textContent?.replace(/\*/g, "").replace(/\s+/g, " ").trim();
    return text || null;
  },
};

const smartRecruitersAdapter: PlatformAdapter = {
  name: "smartrecruiters",
  matches: (url, doc) =>
    /smartrecruiters\.com/i.test(url) ||
    doc.querySelector("oc-oneclick-form, spl-dropzone, spl-input") !== null,
  extractJob: (doc) => {
    const title = queryFirstText(doc, ["h1.job-title", "h1"]);
    const desc = queryFirstBlock(doc, [".job-sections", "[itemprop='description']", "main"]);
    if (!title.text && !desc.text) return null;
    return {
      job_title: title.text,
      job_description: desc.text,
      extraction_source: "platform_adapter",
      extraction_strategy: "adapter:smartrecruiters",
    };
  },
  extractFieldLabel: (el) => {
    const attrLabel = el.getAttribute("label");
    if (attrLabel?.trim()) return attrLabel.replace(/\*/g, "").trim();
    const rootNode = el.getRootNode();
    if (rootNode && "host" in rootNode) {
      const host = (rootNode as ShadowRoot).host as HTMLElement;
      const hostLabel = host.getAttribute("label");
      if (hostLabel?.trim()) return hostLabel.replace(/\*/g, "").trim();
    }
    const slotLbl = el.closest("spl-input, spl-textarea, spl-autocomplete")?.querySelector(
      "[slot='label-content'], label"
    );
    const text = slotLbl?.textContent?.replace(/\*/g, "").replace(/\s+/g, " ").trim();
    return text || null;
  },
};

const ADAPTERS: PlatformAdapter[] = [
  zohoRecruitAdapter,
  greenhouseAdapter,
  leverAdapter,
  workdayAdapter,
  ashbyAdapter,
  smartRecruitersAdapter,
  linkedinAdapter,
  naukriAdapter,
  indeedAdapter,
  genericAtsAdapter,
];

export function findMatchingAdapter(url: string, doc: Document): PlatformAdapter | null {
  return ADAPTERS.find((a) => a.matches(url, doc)) ?? null;
}

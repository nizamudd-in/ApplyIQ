import type {
  ExtractedJobContent,
  ExtractionSourceType,
  JdExtractionStatus,
} from "../shared/schemas";
import { findMatchingAdapter } from "./adapters/adapter";

const JD_SIGNAL_TERMS = [
  "responsibilities",
  "what you will do",
  "what you'll do",
  "requirements",
  "qualifications",
  "required skills",
  "preferred skills",
  "nice to have",
  "experience",
  "about the role",
  "job description",
  "key skills",
  "benefits",
  "apply",
];

const KNOWN_SKILL_TOKENS = [
  "Python",
  "TypeScript",
  "JavaScript",
  "React",
  "Node.js",
  "FastAPI",
  "Django",
  "Flask",
  "PostgreSQL",
  "SQL",
  "Docker",
  "Kubernetes",
  "AWS",
  "GCP",
  "Azure",
  "PyTorch",
  "TensorFlow",
  "LangChain",
  "LLMs",
  "RAG",
  "Git",
  "REST",
  "GraphQL",
  "Java",
  "Go",
  "Rust",
  "C++",
  "Tailwind",
  "Next.js",
];

function stripHtmlText(doc: Document, raw: string): string {
  if (!raw) return "";
  if (raw.includes("<") && raw.includes(">")) {
    const div = doc.createElement("div");
    div.innerHTML = raw;
    return (div.textContent || raw).replace(/\s+/g, " ").trim();
  }
  return raw.replace(/\s+/g, " ").trim();
}

function cleanText(raw: string | undefined | null): string {
  return (raw || "").replace(/\s+/g, " ").trim();
}

function countJdSignals(text: string): number {
  const lower = text.toLowerCase();
  return JD_SIGNAL_TERMS.reduce((acc, term) => (lower.includes(term) ? acc + 1 : acc), 0);
}

function findJobPostingInObject(obj: unknown): Record<string, unknown> | null {
  if (!obj || typeof obj !== "object") return null;
  if (Array.isArray(obj)) {
    for (const item of obj) {
      const found = findJobPostingInObject(item);
      if (found) return found;
    }
    return null;
  }
  const rec = obj as Record<string, unknown>;
  const atType = rec["@type"];
  if (
    atType === "JobPosting" ||
    (Array.isArray(atType) && atType.includes("JobPosting"))
  ) {
    return rec;
  }
  if (Array.isArray(rec["@graph"])) {
    const found = findJobPostingInObject(rec["@graph"]);
    if (found) return found;
  }
  return null;
}

function extractLocationFromJsonLd(locRaw: unknown): string {
  const loc = Array.isArray(locRaw) ? locRaw[0] : locRaw;
  if (!loc || typeof loc !== "object") return "";
  const rec = loc as Record<string, unknown>;
  const addr = rec.address as Record<string, unknown> | undefined;
  if (!addr || typeof addr !== "object") return "";
  const parts = [addr.addressLocality, addr.addressRegion, addr.addressCountry]
    .filter((v): v is string => typeof v === "string" && v.trim().length > 0)
    .map((v) => v.trim());
  return parts.join(", ");
}

function extractSalaryFromJsonLd(salaryRaw: unknown): string {
  if (!salaryRaw || typeof salaryRaw !== "object") return "";
  const rec = salaryRaw as Record<string, unknown>;
  const currency = typeof rec.currency === "string" ? rec.currency : "";
  const val = rec.value as Record<string, unknown> | number | string | undefined;
  if (typeof val === "number" || typeof val === "string") {
    return `${currency} ${val}`.trim();
  }
  if (val && typeof val === "object") {
    const min = val.minValue ?? val.value ?? "";
    const max = val.maxValue ?? "";
    const unit = typeof val.unitText === "string" ? `/${val.unitText.toLowerCase()}` : "";
    if (min || max) {
      return `${currency} ${min}${max ? `-${max}` : ""}${unit}`.trim();
    }
  }
  return "";
}

function extractFromJsonLd(doc: Document): Partial<ExtractedJobContent> | null {
  const scripts = Array.from(doc.querySelectorAll('script[type="application/ld+json"]'));
  for (const script of scripts) {
    try {
      const parsed = JSON.parse(script.textContent || "{}");
      const rec = findJobPostingInObject(parsed);
      if (!rec) continue;
      const org = rec.hiringOrganization as Record<string, unknown> | undefined;
      const descRaw = typeof rec.description === "string" ? rec.description : "";
      const description = stripHtmlText(doc, descRaw).slice(0, 14000);
      const empType = Array.isArray(rec.employmentType)
        ? String(rec.employmentType[0] || "")
        : typeof rec.employmentType === "string"
          ? rec.employmentType
          : "";
      const workMode =
        typeof rec.jobLocationType === "string" && /telecommute/i.test(rec.jobLocationType)
          ? "Remote"
          : "";

      return {
        job_title: typeof rec.title === "string" ? rec.title.trim() : "",
        company_name: typeof org?.name === "string" ? org.name.trim() : "",
        location: extractLocationFromJsonLd(rec.jobLocation),
        employment_type: empType.trim(),
        work_mode: workMode,
        salary: extractSalaryFromJsonLd(rec.baseSalary),
        job_description: description,
        extraction_source: "json_ld",
        extraction_strategy: "json_ld:JobPosting",
      };
    } catch {
      // ignore malformed JSON-LD
    }
  }
  return null;
}

function extractFromMeta(doc: Document): Partial<ExtractedJobContent> {
  const ogTitle =
    doc.querySelector('meta[property="og:title"]')?.getAttribute("content")?.trim() ||
    doc.querySelector('meta[name="twitter:title"]')?.getAttribute("content")?.trim() ||
    "";
  const ogSite =
    doc.querySelector('meta[property="og:site_name"]')?.getAttribute("content")?.trim() || "";
  const metaDesc =
    doc.querySelector('meta[property="og:description"]')?.getAttribute("content")?.trim() ||
    doc.querySelector('meta[name="description"]')?.getAttribute("content")?.trim() ||
    "";
  return {
    job_title: ogTitle,
    company_name: ogSite,
    job_description: metaDesc,
    extraction_source: "meta_tags",
    extraction_strategy: "meta:opengraph",
  };
}

function extractFromSemanticDom(doc: Document): Partial<ExtractedJobContent> | null {
  const selectors = [
    '[itemprop="description"]',
    '[data-testid="job-description"]',
    '[data-testid*="job-description"]',
    "#job-description",
    "#jobDescription",
    ".job-description",
    ".job_description",
    '[class*="job-description"]',
    '[class*="jobDescription"]',
  ];
  for (const sel of selectors) {
    const el = doc.querySelector(sel);
    if (!el) continue;
    const clone = el.cloneNode(true) as Element;
    clone.querySelectorAll("script, style, noscript, form, nav, footer").forEach((n) => n.remove());
    const text = cleanText(clone.textContent);
    if (text.length >= 40) {
      return {
        job_title: cleanText(doc.querySelector("h1")?.textContent),
        company_name: cleanText(
          doc.querySelector('[data-testid="company-name"], [data-company], .company-name, .employer-name')
            ?.textContent
        ),
        job_description: text.slice(0, 14000),
        extraction_source: "generic_dom",
        extraction_strategy: `semantic_dom:${sel}`,
      };
    }
  }
  return null;
}

function extractFromVisibleContainers(doc: Document): Partial<ExtractedJobContent> | null {
  const candidates = Array.from(doc.querySelectorAll("main, article, section, [role='main'], div"));
  let bestText = "";
  let bestScore = 0;

  for (const el of candidates) {
    // Skip navigation, header, footer, or pure form containers
    if (el.closest("nav, footer, header")) continue;
    const clone = el.cloneNode(true) as Element;
    clone.querySelectorAll("script, style, noscript, form, nav, footer, header").forEach((n) => n.remove());
    const text = cleanText(clone.textContent);
    if (text.length < 120 || text.length > 25000) continue;

    const signals = countJdSignals(text);
    if (signals < 2) continue;

    // Prefer tighter containers with high signal density
    const score = signals * 100 - Math.floor(text.length / 400);
    if (score > bestScore) {
      bestScore = score;
      bestText = text;
    }
  }

  if (!bestText) return null;
  return {
    job_title: cleanText(doc.querySelector("h1")?.textContent) || cleanText(doc.title),
    company_name: cleanText(
      doc.querySelector('[data-testid="company-name"], [data-company], .company-name, .employer-name')
        ?.textContent
    ),
    job_description: bestText.slice(0, 14000),
    extraction_source: "generic_dom",
    extraction_strategy: "visible_text:scored_container",
  };
}

function findEmbeddedJobNode(obj: unknown, depth = 0): Record<string, unknown> | null {
  if (depth > 6 || !obj || typeof obj !== "object") return null;
  if (Array.isArray(obj)) {
    for (const item of obj.slice(0, 15)) {
      const found = findEmbeddedJobNode(item, depth + 1);
      if (found) return found;
    }
    return null;
  }
  const rec = obj as Record<string, unknown>;
  const descCandidate =
    rec.jobDescription ?? rec.job_description ?? rec.descriptionHtml ?? rec.description;
  const titleCandidate = rec.jobTitle ?? rec.job_title ?? rec.title;
  if (
    typeof descCandidate === "string" &&
    descCandidate.trim().length >= 80 &&
    typeof titleCandidate === "string" &&
    titleCandidate.trim().length >= 2
  ) {
    return rec;
  }
  for (const val of Object.values(rec)) {
    if (val && typeof val === "object") {
      const found = findEmbeddedJobNode(val, depth + 1);
      if (found) return found;
    }
  }
  return null;
}

function extractFromEmbeddedState(doc: Document): Partial<ExtractedJobContent> | null {
  const scripts = Array.from(
    doc.querySelectorAll('#__NEXT_DATA__, script[type="application/json"], script[data-job-state]')
  );
  for (const script of scripts) {
    try {
      const parsed = JSON.parse(script.textContent || "{}");
      const node = findEmbeddedJobNode(parsed);
      if (!node) continue;
      const rawDesc = String(
        node.jobDescription ?? node.job_description ?? node.descriptionHtml ?? node.description ?? ""
      );
      const description = stripHtmlText(doc, rawDesc).slice(0, 14000);
      if (description.length < 60) continue;
      return {
        job_title: cleanText(String(node.jobTitle ?? node.job_title ?? node.title ?? "")),
        company_name: cleanText(
          String(node.companyName ?? node.company_name ?? node.company ?? "")
        ),
        location: cleanText(String(node.location ?? node.jobLocation ?? "")),
        employment_type: cleanText(String(node.employmentType ?? node.employment_type ?? "")),
        job_description: description,
        extraction_source: "embedded_state",
        extraction_strategy: `embedded_state:${script.id || "json_script"}`,
      };
    } catch {
      // ignore malformed JSON
    }
  }
  return null;
}

function extractNormalizedDetails(
  doc: Document,
  description: string
): {
  responsibilities: string[];
  required_skills: string[];
  preferred_skills: string[];
  qualifications: string[];
  experience_requirements: string;
  work_mode: string;
  salary: string;
  application_url: string;
} {
  const responsibilities: string[] = [];
  const qualifications: string[] = [];
  const required_skills: string[] = [];
  const preferred_skills: string[] = [];

  // Extract bullet items or sentences under recognizable headings
  const listItems = Array.from(doc.querySelectorAll("li"))
    .filter((li) => !li.closest("nav, footer, header"))
    .map((li) => cleanText(li.textContent))
    .filter((t) => t.length >= 15 && t.length <= 280);

  for (const item of listItems) {
    const lower = item.toLowerCase();
    if (
      /^(build|design|develop|implement|architect|collaborate|lead|maintain|own|create|write)\b/i.test(
        item
      ) &&
      responsibilities.length < 8
    ) {
      responsibilities.push(item);
    } else if (
      /(bachelor|master|degree|experience|years|proficient|knowledge of|familiarity)/i.test(lower) &&
      qualifications.length < 8
    ) {
      qualifications.push(item);
    }
  }

  for (const skill of KNOWN_SKILL_TOKENS) {
    const escaped = skill.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const regex = new RegExp(`(^|[^a-z0-9])${escaped}([^a-z0-9]|$)`, "i");
    if (regex.test(description)) {
      const idx = description.toLowerCase().indexOf(skill.toLowerCase());
      const windowBefore = description.slice(Math.max(0, idx - 120), idx).toLowerCase();
      if (/(preferred|nice to have|bonus|plus)/i.test(windowBefore)) {
        if (!preferred_skills.includes(skill)) preferred_skills.push(skill);
      } else if (!required_skills.includes(skill)) {
        required_skills.push(skill);
      }
    }
  }

  const expMatch = description.match(/(\d+\+?\s*(?:-\s*\d+)?\s*years?\s+(?:of\s+)?experience)/i);
  const experience_requirements = expMatch ? expMatch[1] : "";

  let work_mode = "";
  if (/\bremote\b/i.test(description)) work_mode = "Remote";
  else if (/\bhybrid\b/i.test(description)) work_mode = "Hybrid";
  else if (/\bonsite\b|\bon-site\b/i.test(description)) work_mode = "Onsite";

  const salMatch = description.match(
    /(?:[$₹€£]\s?\d[\d,]*(?:\s?[kKmM])?(?:\s*[-–to]+\s*[$₹€£]?\s?\d[\d,]*(?:\s?[kKmM])?)?(?:\s*(?:per year|\/yr|annually|LPA))?)/
  );
  const salary = salMatch ? salMatch[0].trim() : "";

  const applyEl = doc.querySelector(
    'a[href*="apply"], a[data-qa*="apply"], button[data-qa*="apply"]'
  ) as HTMLAnchorElement | null;
  const application_url = applyEl?.href || "";

  return {
    responsibilities,
    required_skills,
    preferred_skills,
    qualifications,
    experience_requirements,
    work_mode,
    salary,
    application_url,
  };
}

function computeScoresAndStatus(params: {
  title: string;
  company: string;
  location: string;
  description: string;
  source: ExtractionSourceType;
  skillsCount: number;
}): {
  completeness_score: number;
  source_reliability: number;
  confidence: number;
  jd_status: JdExtractionStatus;
} {
  const { title, company, location, description, source, skillsCount } = params;
  const descLen = description.trim().length;
  const signals = countJdSignals(description);

  const reliabilityMap: Record<ExtractionSourceType, number> = {
    json_ld: 0.95,
    platform_adapter: 0.9,
    embedded_state: 0.85,
    semantic_dom: 0.8,
    generic_dom: 0.78,
    visible_text: 0.68,
    meta_tags: 0.45,
    manual: 0.95,
  };
  const source_reliability = reliabilityMap[source] ?? 0.6;

  let completeness = 0;
  if (title) completeness += 0.15;
  if (company) completeness += 0.1;
  if (location) completeness += 0.05;
  if (descLen >= 40) completeness += 0.2;
  if (descLen >= 90) completeness += 0.2;
  if (descLen >= 300) completeness += 0.1;
  if (signals >= 1) completeness += 0.1;
  if (skillsCount >= 1) completeness += 0.1;
  completeness = Math.min(1, Number(completeness.toFixed(2)));

  let jd_status: JdExtractionStatus = "NOT_FOUND";
  if (descLen < 35) {
    jd_status = "NOT_FOUND";
  } else if (
    (descLen >= 150 || (descLen >= 90 && signals >= 1)) &&
    source !== "meta_tags"
  ) {
    jd_status = "EXTRACTED";
  } else if (descLen >= 40 && signals === 0 && source === "visible_text") {
    jd_status = "LOW_CONFIDENCE";
  } else {
    jd_status = "PARTIAL";
  }

  let confidence = 0.3;
  if (title) confidence += 0.2;
  if (company) confidence += 0.15;
  if (descLen >= 90) confidence += 0.2;
  if (source === "json_ld" || source === "platform_adapter") confidence += 0.15;
  else if (source === "embedded_state") confidence += 0.1;
  confidence = Math.min(1, Number(confidence.toFixed(2)));

  return {
    completeness_score: completeness,
    source_reliability,
    confidence,
    jd_status,
  };
}

export function extractJobFromDocument(doc: Document, pageUrl: string): ExtractedJobContent {
  const jsonLd = extractFromJsonLd(doc);
  const adapterObj = findMatchingAdapter(pageUrl, doc);
  const adapter = adapterObj?.extractJob(doc, pageUrl) ?? null;
  const meta = extractFromMeta(doc);
  const semantic = extractFromSemanticDom(doc);
  const visible = extractFromVisibleContainers(doc);
  const embedded = extractFromEmbeddedState(doc);

  // Ordered candidates (platform adapter can override JSON-LD when preferAdapterOverJsonLd is set)
  const ordered: Partial<ExtractedJobContent>[] = adapterObj?.preferAdapterOverJsonLd
    ? [adapter ?? {}, jsonLd ?? {}, semantic ?? {}, embedded ?? {}, visible ?? {}, meta]
    : [jsonLd ?? {}, adapter ?? {}, semantic ?? {}, visible ?? {}, embedded ?? {}, meta];

  const pick = (key: keyof ExtractedJobContent): { value: string; strategy: string } => {
    for (const src of ordered) {
      const val = src[key];
      if (typeof val === "string" && val.trim().length > 0) {
        return { value: val.trim(), strategy: src.extraction_strategy || "unknown" };
      }
    }
    return { value: "", strategy: "none" };
  };

  // Pick richest description among priority sources (avoiding short meta description overriding full DOM JD)
  let bestDesc = "";
  let descSource: ExtractionSourceType = "meta_tags";
  let descStrategy = "none";
  for (const src of ordered) {
    const d = typeof src.job_description === "string" ? src.job_description.trim() : "";
    if (d.length >= 40) {
      bestDesc = d;
      descSource = src.extraction_source || "visible_text";
      descStrategy = src.extraction_strategy || "dom";
      break;
    }
  }
  if (!bestDesc && meta.job_description && meta.job_description.trim().length >= 35) {
    bestDesc = meta.job_description.trim();
    descSource = "meta_tags";
    descStrategy = "meta:opengraph";
  }

  const titlePick = pick("job_title");
  const companyPick = pick("company_name");
  const locationPick = pick("location");
  const empPick = pick("employment_type");
  const workModePick = pick("work_mode");
  const salaryPick = pick("salary");
  const expPick = pick("experience_requirements");
  const applyPick = pick("application_url");

  const job_title = titlePick.value || cleanText(doc.querySelector("h1")?.textContent) || cleanText(doc.title);
  const normalized = extractNormalizedDetails(doc, bestDesc);

  const scores = computeScoresAndStatus({
    title: job_title,
    company: companyPick.value,
    location: locationPick.value,
    description: bestDesc,
    source: descSource,
    skillsCount: normalized.required_skills.length + normalized.preferred_skills.length,
  });

  return {
    page_url: pageUrl,
    page_title: doc.title || job_title,
    job_title,
    company_name: companyPick.value,
    location: locationPick.value,
    employment_type: empPick.value,
    work_mode: workModePick.value || normalized.work_mode,
    salary: salaryPick.value || normalized.salary,
    experience_requirements: expPick.value || normalized.experience_requirements,
    application_url: applyPick.value || normalized.application_url || pageUrl,
    job_description: bestDesc,
    responsibilities: normalized.responsibilities,
    required_skills: normalized.required_skills,
    preferred_skills: normalized.preferred_skills,
    qualifications: normalized.qualifications,
    extraction_source: descSource,
    extraction_strategy: descStrategy,
    extraction_confidence: scores.confidence,
    completeness_score: scores.completeness_score,
    source_reliability: scores.source_reliability,
    jd_status: scores.jd_status,
    extraction_timestamp: new Date().toISOString(),
    original_source_url: pageUrl,
    field_evidence: {
      job_title: titlePick.strategy,
      company_name: companyPick.strategy,
      location: locationPick.strategy,
      job_description: descStrategy,
    },
  };
}

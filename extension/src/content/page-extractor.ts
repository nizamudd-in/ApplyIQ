import type { ExtractedJobContent } from "../shared/schemas";
import { findMatchingAdapter } from "./adapters/adapter";

function stripHtmlText(raw: string): string {
  return raw.replace(/\s+/g, " ").trim();
}

function extractFromJsonLd(doc: Document): Partial<ExtractedJobContent> | null {
  const scripts = Array.from(doc.querySelectorAll('script[type="application/ld+json"]'));
  for (const script of scripts) {
    try {
      const parsed = JSON.parse(script.textContent || "{}") as Record<string, unknown>;
      const items = Array.isArray(parsed) ? parsed : [parsed];
      for (const item of items) {
        const rec = item as Record<string, unknown>;
        if (rec["@type"] === "JobPosting") {
          const org = rec.hiringOrganization as Record<string, unknown> | undefined;
          const loc = rec.jobLocation as Record<string, unknown> | undefined;
          const addr = loc?.address as Record<string, unknown> | undefined;
          const descRaw = typeof rec.description === "string" ? rec.description : "";
          const descDiv = doc.createElement("div");
          descDiv.innerHTML = descRaw;
          const description = stripHtmlText(descDiv.textContent || descRaw);

          return {
            job_title: typeof rec.title === "string" ? rec.title.trim() : "",
            company_name: typeof org?.name === "string" ? org.name.trim() : "",
            location:
              typeof addr?.addressLocality === "string" ? addr.addressLocality.trim() : "",
            employment_type:
              typeof rec.employmentType === "string" ? rec.employmentType.trim() : "",
            job_description: description,
            extraction_source: "json_ld",
          };
        }
      }
    } catch {
      // ignore malformed JSON-LD blocks
    }
  }
  return null;
}

function extractFromMeta(doc: Document): Partial<ExtractedJobContent> {
  const ogTitle =
    doc.querySelector('meta[property="og:title"]')?.getAttribute("content")?.trim() || "";
  const ogSite =
    doc.querySelector('meta[property="og:site_name"]')?.getAttribute("content")?.trim() || "";
  const metaDesc =
    doc.querySelector('meta[name="description"]')?.getAttribute("content")?.trim() || "";
  return {
    job_title: ogTitle,
    company_name: ogSite,
    job_description: metaDesc,
  };
}

function extractGenericDom(doc: Document): Partial<ExtractedJobContent> {
  const h1 = doc.querySelector("h1")?.textContent?.trim() || doc.title || "";
  const companyEl = doc.querySelector(
    '[data-testid="company-name"], [data-company], .company-name, .employer-name'
  );
  const company = companyEl?.textContent?.trim() || "";

  const jdContainer = doc.querySelector(
    '[data-testid="job-description"], #job-description, .job-description, main, article'
  );
  let description = "";
  if (jdContainer) {
    const clone = jdContainer.cloneNode(true) as Element;
    clone.querySelectorAll("script, style, noscript, form, nav, footer").forEach((n) => n.remove());
    description = stripHtmlText(clone.textContent || "").slice(0, 12000);
  }

  return {
    job_title: h1,
    company_name: company,
    job_description: description,
    extraction_source: "generic_dom",
  };
}

export function extractJobFromDocument(doc: Document, pageUrl: string): ExtractedJobContent {
  const jsonLd = extractFromJsonLd(doc);
  const adapter = findMatchingAdapter(pageUrl, doc)?.extractJob(doc, pageUrl) ?? null;
  const meta = extractFromMeta(doc);
  const generic = extractGenericDom(doc);

  const job_title =
    jsonLd?.job_title || adapter?.job_title || meta.job_title || generic.job_title || "";
  const company_name =
    jsonLd?.company_name ||
    adapter?.company_name ||
    meta.company_name ||
    generic.company_name ||
    "";
  const job_description =
    jsonLd?.job_description ||
    adapter?.job_description ||
    generic.job_description ||
    meta.job_description ||
    "";

  const extraction_source = jsonLd?.job_description
    ? "json_ld"
    : adapter?.job_description
      ? "platform_adapter"
      : generic.job_description
        ? "generic_dom"
        : "meta_tags";

  let confidence = 0.35;
  if (job_title) confidence += 0.2;
  if (company_name) confidence += 0.15;
  if (job_description.length > 100) confidence += 0.2;
  if (extraction_source === "json_ld") confidence += 0.1;

  return {
    page_url: pageUrl,
    page_title: doc.title || job_title,
    job_title,
    company_name,
    location: jsonLd?.location || adapter?.location || "",
    employment_type: jsonLd?.employment_type || "",
    job_description,
    extraction_source,
    extraction_confidence: Math.min(1, Number(confidence.toFixed(2))),
  };
}

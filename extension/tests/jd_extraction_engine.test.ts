import { describe, expect, it } from "vitest";
import { extractJobFromDocument } from "../src/content/page-extractor";
import { attachSpaAndMutationObserver, scanCurrentPage } from "../src/content/content-script";

function docFromHtml(html: string, _url = "https://example.com/job"): Document {
  return new DOMParser().parseFromString(html, "text/html");
}

describe("Multi-strategy JD Extraction Engine", () => {
  it("extracts Greenhouse job details page", () => {
    const doc = docFromHtml(
      `<html><body>
        <h1 class="app-title">Senior AI Engineer</h1>
        <span class="company-name">at Anthropic</span>
        <div class="location">San Francisco, CA</div>
        <div id="content">
          <h3>Responsibilities</h3>
          <ul><li>Build reliable LLM evaluation pipelines and Python services.</li></ul>
          <h3>Requirements</h3>
          <ul><li>3+ years of experience with Python, FastAPI, and PyTorch.</li></ul>
        </div>
        <a class="apply-button" href="https://boards.greenhouse.io/anthropic/jobs/1#app">Apply</a>
      </body></html>`,
      "https://boards.greenhouse.io/anthropic/jobs/1"
    );
    const res = extractJobFromDocument(doc, "https://boards.greenhouse.io/anthropic/jobs/1");
    expect(res.job_title).toBe("Senior AI Engineer");
    expect(res.company_name).toBe("Anthropic");
    expect(res.location).toBe("San Francisco, CA");
    expect(res.jd_status).toBe("EXTRACTED");
    expect(res.extraction_source).toBe("platform_adapter");
    expect(res.required_skills).toContain("Python");
    expect(res.required_skills).toContain("FastAPI");
    expect(res.completeness_score).toBeGreaterThanOrEqual(0.7);
  });

  it("extracts Lever job details page", () => {
    const doc = docFromHtml(
      `<html><body>
        <div class="posting-headline">
          <h2>Applied ML Engineer</h2>
          <div class="posting-categories">
            <span class="location">Remote</span>
            <span class="commitment">Full-time</span>
          </div>
        </div>
        <div data-qa="job-description">
          <p>Responsibilities: Design RAG architectures using Python, Docker, and PostgreSQL. Requirements: 2+ years of experience in backend systems.</p>
        </div>
      </body></html>`,
      "https://jobs.lever.co/acme/123"
    );
    const res = extractJobFromDocument(doc, "https://jobs.lever.co/acme/123");
    expect(res.job_title).toBe("Applied ML Engineer");
    expect(res.location).toBe("Remote");
    expect(res.employment_type).toBe("Full-time");
    expect(res.jd_status).toBe("EXTRACTED");
    expect(res.required_skills).toContain("Python");
  });

  it("extracts Workday job posting details", () => {
    const doc = docFromHtml(
      `<html><body>
        <h2 data-automation-id="jobPostingHeader">Backend Software Engineer</h2>
        <div data-automation-id="locations">Hyderabad, India</div>
        <div data-automation-id="time">Full time</div>
        <div data-automation-id="jobPostingDescription">
          Responsibilities: Develop microservices in Python and TypeScript on AWS. Qualifications: Bachelor degree and 2+ years of experience.
        </div>
      </body></html>`,
      "https://acme.wd5.myworkdayjobs.com/en-US/Careers/job/Backend-Engineer_R123"
    );
    const res = extractJobFromDocument(
      doc,
      "https://acme.wd5.myworkdayjobs.com/en-US/Careers/job/Backend-Engineer_R123"
    );
    expect(res.job_title).toBe("Backend Software Engineer");
    expect(res.location).toBe("Hyderabad, India");
    expect(res.jd_status).toBe("EXTRACTED");
    expect(res.extraction_strategy).toBe("adapter:workday");
  });

  it("extracts Zoho Recruit job details when present", () => {
    const doc = docFromHtml(
      `<html><body>
        <h1 class="cw-job-title">AI Intern</h1>
        <div class="cw-company-name">Zoho Corp</div>
        <div class="cw-job-desc">
          Responsibilities: Build NLP prototypes using Python and REST APIs. Requirements: Strong fundamentals in machine learning and SQL.
        </div>
      </body></html>`,
      "https://careers.zohorecruit.com/jobs/Careers/123"
    );
    const res = extractJobFromDocument(doc, "https://careers.zohorecruit.com/jobs/Careers/123");
    expect(res.job_title).toBe("AI Intern");
    expect(res.company_name).toBe("Zoho Corp");
    expect(res.jd_status).toBe("EXTRACTED");
  });

  it("extracts LinkedIn and Naukri job pages", () => {
    const linkedinDoc = docFromHtml(
      `<html><body>
        <h1 class="job-details-jobs-unified-top-card__job-title">Generative AI Engineer</h1>
        <div class="job-details-jobs-unified-top-card__company-name"><a>DeepTech</a></div>
        <div class="jobs-description__content">
          About the role: Build LLM agents with Python, LangChain, and Docker. Requirements: 1+ years of experience.
        </div>
      </body></html>`,
      "https://www.linkedin.com/jobs/view/999/"
    );
    const liRes = extractJobFromDocument(linkedinDoc, "https://www.linkedin.com/jobs/view/999/");
    expect(liRes.job_title).toBe("Generative AI Engineer");
    expect(liRes.company_name).toBe("DeepTech");
    expect(liRes.jd_status).toBe("EXTRACTED");

    const naukriDoc = docFromHtml(
      `<html><body>
        <h1 class="styles_jd-header-title__abc">Python Developer</h1>
        <div class="styles_jd-header-comp-name__xyz"><a>CloudIndia</a></div>
        <div class="styles_jhc__exp__1">1-3 Yrs</div>
        <div class="styles_JDC__dang-inner-html__2">
          Responsibilities: Build FastAPI endpoints and PostgreSQL schemas. Qualifications: Experience with Git and Docker.
        </div>
      </body></html>`,
      "https://www.naukri.com/job-listings-python-developer-123"
    );
    const nkRes = extractJobFromDocument(
      naukriDoc,
      "https://www.naukri.com/job-listings-python-developer-123"
    );
    expect(nkRes.job_title).toBe("Python Developer");
    expect(nkRes.company_name).toBe("CloudIndia");
    expect(nkRes.experience_requirements).toBe("1-3 Yrs");
    expect(nkRes.jd_status).toBe("EXTRACTED");
  });

  it("extracts from embedded hydration state (__NEXT_DATA__) when DOM is minimal", () => {
    const doc = docFromHtml(
      `<html><head>
        <script id="__NEXT_DATA__" type="application/json">
          {"props":{"pageProps":{"job":{"jobTitle":"ML Platform Engineer","companyName":"HydrateAI","location":"Remote","jobDescription":"Responsibilities: Build scalable training pipelines with Python, PyTorch, and Kubernetes. Requirements: 2+ years of experience."}}}}
        </script>
      </head><body><div id="__next"></div></body></html>`,
      "https://hydrateai.com/careers/ml-platform"
    );
    const res = extractJobFromDocument(doc, "https://hydrateai.com/careers/ml-platform");
    expect(res.job_title).toBe("ML Platform Engineer");
    expect(res.company_name).toBe("HydrateAI");
    expect(res.extraction_source).toBe("embedded_state");
    expect(res.jd_status).toBe("EXTRACTED");
  });

  it("does not treat title-only or form-only pages as a complete JD", () => {
    const formOnly = docFromHtml(
      `<html><body>
        <h1>Candidate Application Form</h1>
        <form>
          <label for="fn">First Name</label><input id="fn" type="text" />
          <label for="em">Email</label><input id="em" type="email" />
        </form>
      </body></html>`,
      "https://apply.example.com/form"
    );
    const res = extractJobFromDocument(formOnly, "https://apply.example.com/form");
    expect(res.jd_status).toBe("NOT_FOUND");
    expect(res.completeness_score).toBeLessThan(0.4);
  });

  it("distinguishes PARTIAL descriptions and supports dynamic MutationObserver updates", async () => {
    const partialDoc = docFromHtml(
      `<html><body>
        <h1>Software Engineer</h1>
        <div class="job-description">Short summary: Build Python APIs for our team.</div>
      </body></html>`,
      "https://example.com/jobs/short"
    );
    const partial = extractJobFromDocument(partialDoc, "https://example.com/jobs/short");
    expect(partial.jd_status).toBe("PARTIAL");

    // Dynamic injection test
    document.body.innerHTML = `<div id="app"><h1>Loading...</h1></div>`;
    let latestTitle = "";
    const cleanup = attachSpaAndMutationObserver((scan) => {
      latestTitle = scan.job.job_title;
    });
    document.body.innerHTML = `<div id="app"><h1 class="app-title">Dynamic AI Role</h1><div id="content">Responsibilities: Build scalable Python and React web applications. Requirements: 2+ years of software engineering experience with FastAPI and SQL.</div></div>`;
    await new Promise((r) => setTimeout(r, 400));
    const scanned = scanCurrentPage(document, "https://boards.greenhouse.io/dyn/jobs/1");
    cleanup();
    expect(scanned.job.job_title).toBe("Dynamic AI Role");
    expect(scanned.job.jd_status).toBe("EXTRACTED");
    expect(latestTitle || scanned.job.job_title).toBe("Dynamic AI Role");
  });
});

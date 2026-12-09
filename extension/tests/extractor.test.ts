import { describe, expect, it } from "vitest";
import { detectFormFields } from "../src/content/form-detector";
import { extractJobFromDocument } from "../src/content/page-extractor";

describe("Extension page extraction and form detection", () => {
  it("extracts JSON-LD JobPosting with high confidence", () => {
    document.body.innerHTML = `
      <script type="application/ld+json">
      {
        "@type": "JobPosting",
        "title": "Software Engineering Intern",
        "hiringOrganization": { "name": "Example Corp" },
        "jobLocation": { "address": { "addressLocality": "Hyderabad" } },
        "employmentType": "INTERN",
        "description": "<p>Build backend APIs with Python and FastAPI. Requires SQL and TypeScript.</p>"
      }
      </script>
      <h1>Software Engineering Intern</h1>
    `;
    const job = extractJobFromDocument(document, "https://example.com/jobs/123");
    expect(job.job_title).toBe("Software Engineering Intern");
    expect(job.company_name).toBe("Example Corp");
    expect(job.location).toBe("Hyderabad");
    expect(job.extraction_source).toBe("json_ld");
    expect(job.extraction_confidence).toBeGreaterThanOrEqual(0.8);
  });

  it("falls back to generic visible DOM extraction and strips scripts", () => {
    document.body.innerHTML = `
      <main>
        <h1>Backend Developer</h1>
        <div class="company-name">Acme Inc</div>
        <div id="job-description">
          <script>alert("xss")</script>
          We are looking for a Backend Developer with Python, FastAPI, PostgreSQL, and Docker experience to build reliable services.
        </div>
      </main>
    `;
    const job = extractJobFromDocument(document, "https://acme.example.com/apply");
    expect(job.job_title).toBe("Backend Developer");
    expect(job.company_name).toBe("Acme Inc");
    expect(job.job_description).not.toContain("alert");
    expect(job.extraction_source).toBe("generic_dom");
  });

  it("detects supported controls, resolves labels/ARIA, and ignores sensitive/hidden/disabled fields", () => {
    document.body.innerHTML = `
      <form>
        <label for="full_name">Full Name</label>
        <input id="full_name" name="full_name" type="text" required />

        <input aria-label="Email Address" name="email" type="email" />

        <label>Why this role?<textarea name="why_role"></textarea></label>

        <label for="work_auth">Work Authorization</label>
        <select id="work_auth" name="work_auth">
          <option value="yes">Yes</option>
          <option value="no">No</option>
        </select>

        <label for="resume_file">Resume</label>
        <input id="resume_file" type="file" />

        <!-- Must be ignored -->
        <input type="password" name="password" />
        <input type="text" name="otp_code" aria-label="One-time OTP" />
        <input type="hidden" name="csrf_token" value="abc" />
        <input type="text" name="disabled_field" disabled />
        <input type="text" name="hidden_field" style="display: none" />
        <button type="submit">Submit Application</button>
      </form>
    `;

    const fields = detectFormFields(document);
    const names = fields.map((f) => f.name || f.id);
    expect(names).toEqual(["full_name", "email", "why_role", "work_auth", "resume_file"]);
    expect(fields.find((f) => f.name === "email")?.label).toBe("Email Address");
    expect(fields.find((f) => f.id === "resume_file")?.is_file_input).toBe(true);
    expect(names).not.toContain("password");
    expect(names).not.toContain("otp_code");
    expect(names).not.toContain("csrf_token");
    expect(names).not.toContain("disabled_field");
    expect(names).not.toContain("hidden_field");
  });
});

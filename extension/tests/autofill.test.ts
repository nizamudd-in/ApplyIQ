import fs from "fs";
import path from "path";
import { describe, expect, it, vi } from "vitest";
import { performAutofill } from "../src/content/autofill-engine";
import { detectFormFields } from "../src/content/form-detector";
import { extractJobFromDocument } from "../src/content/page-extractor";

describe("Mock job page end-to-end extension acceptance", () => {
  it("extracts mock-job.html, fills supported fields, reports file input and never clicks submit", () => {
    const html = fs.readFileSync(
      path.resolve(__dirname, "../../frontend/public/mock-job.html"),
      "utf-8"
    );
    document.documentElement.innerHTML = html;

    const submitSpy = vi.fn((e: Event) => e.preventDefault());
    const form = document.getElementById("mock-application-form")!;
    form.addEventListener("submit", submitSpy);

    const job = extractJobFromDocument(document, "http://localhost:5173/mock-job.html");
    expect(job.job_title).toBe("Software Engineering Intern");
    expect(job.company_name).toBe("Example Company");
    expect(job.extraction_source).toBe("json_ld");

    const fields = detectFormFields(document);
    expect(fields.length).toBe(10);

    const inputEvents: string[] = [];
    document.getElementById("full_name")!.addEventListener("input", () => inputEvents.push("full_name"));

    const report = performAutofill(
      document,
      [
        { field_id: "full_name", value: "Alex Rivera" },
        { field_id: "email", value: "alex@example.com" },
        { field_id: "phone", value: "+1-555-0101" },
        { field_id: "linkedin", value: "https://linkedin.com/in/alex" },
        { field_id: "github", value: "https://github.com/alex" },
        { field_id: "university", value: "State University" },
        { field_id: "project_experience", value: "Built JobPilot in Python." },
        { field_id: "why_role", value: "Excited to build backend APIs.", skip: true },
        { field_id: "nonexistent_field", value: "test" },
      ],
      ["work_authorization"]
    );

    expect(report.filled).toEqual([
      "full_name",
      "email",
      "phone",
      "linkedin",
      "github",
      "university",
      "project_experience",
    ]);
    expect(report.skipped).toEqual(["why_role"]);
    expect(report.failed).toEqual(["nonexistent_field"]);
    expect(report.needs_user_input).toEqual(["work_authorization"]);
    expect(report.resume_attachment).toBe("USER_ACTION_REQUIRED");
    expect(report.submission_performed).toBe(false);

    // Controlled input event dispatched & value persisted
    expect(inputEvents).toEqual(["full_name"]);
    expect((document.getElementById("full_name") as HTMLInputElement).value).toBe("Alex Rivera");

    // Submit button was NEVER clicked
    expect(submitSpy).not.toHaveBeenCalled();
  });
});

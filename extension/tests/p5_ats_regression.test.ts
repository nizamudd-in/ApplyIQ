import { describe, expect, it, vi } from "vitest";
import { performAutofillAsync, undoLastAutofill } from "../src/content/autofill-engine";
import { attachSpaAndMutationObserver } from "../src/content/content-script";
import { detectFormFields } from "../src/content/form-detector";

describe("P5: Sanitized ATS regression suite & MutationObserver throttling", () => {
  it("detects, autofills, and undoes a Workday-style application form without submitting", async () => {
    let submitted = false;
    document.body.innerHTML = `
      <form id="wd-form">
        <div data-automation-id="formField-firstName">
          <label for="wd-fn">First Name *</label>
          <input id="wd-fn" type="text" />
        </div>
        <div data-automation-id="workExperience-1">
          <div data-automation-id="formField-company">
            <label for="wd-co">Company</label>
            <input id="wd-co" type="text" />
          </div>
        </div>
        <div data-automation-id="formField-resume">
          <label for="wd-res">Resume</label>
          <input id="wd-res" type="file" />
        </div>
        <button type="submit">Submit</button>
      </form>
    `;
    document.getElementById("wd-form")!.addEventListener("submit", () => {
      submitted = true;
    });

    const fields = detectFormFields(document, "https://acme.wd1.myworkdayjobs.com/en-US/jobs/1/apply");
    const byLabel = Object.fromEntries(fields.map((f) => [f.label, f]));
    expect(byLabel["First Name"]).toBeDefined();
    expect(byLabel["Company"].section_kind).toBe("experience");
    expect(byLabel["Company"].section_index).toBe(0);
    expect(byLabel["Resume"].is_file_input).toBe(true);

    const report = await performAutofillAsync(document, [
      { field_id: byLabel["First Name"].field_id, value: "Mohammed" },
      { field_id: byLabel["Company"].field_id, value: "VeMa Nexus Solutions" },
      { field_id: byLabel["Resume"].field_id, value: "" },
    ]);

    expect(report.filled).toHaveLength(2);
    expect(report.resume_attachment).toBe("USER_ACTION_REQUIRED");
    expect(report.submission_performed).toBe(false);
    expect(submitted).toBe(false);

    const undo = undoLastAutofill(document);
    expect(undo.restored).toHaveLength(2);
    expect((document.getElementById("wd-fn") as HTMLInputElement).value).toBe("");
  });

  it("ignores irrelevant leaf DOM mutations while reacting to injected form fields", async () => {
    document.body.innerHTML = `<div id="status-badge">Idle</div><div id="form-slot"></div>`;
    const onUpdate = vi.fn();
    const detach = attachSpaAndMutationObserver(onUpdate);

    // Irrelevant leaf mutation should not trigger re-scan
    const badge = document.getElementById("status-badge")!;
    const span = document.createElement("span");
    span.textContent = "tick";
    badge.appendChild(span);

    await new Promise((r) => setTimeout(r, 380));
    expect(onUpdate).not.toHaveBeenCalled();

    // Form field injection should trigger re-scan
    document.getElementById("form-slot")!.innerHTML = `
      <label for="dyn-email">Email</label>
      <input id="dyn-email" type="email" />
    `;
    await new Promise((r) => setTimeout(r, 380));
    expect(onUpdate).toHaveBeenCalledTimes(1);
    expect(onUpdate.mock.calls[0][0].fields.map((f: { label: string }) => f.label)).toContain("Email");

    detach();
  });
});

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

  it("detects and autofills real Workday My Experience widgets (fkit IDs, spinbuttons, listbox+ghost input, and searchable prompts)", async () => {
    document.body.innerHTML = `
      <div data-automation-id="applyFlowMyExpPage">
        <div data-automation-id="formField-jobTitle" data-fkit-id="workExperience-4--jobTitle">
          <label for="workExperience-4--jobTitle">Job Title*</label>
          <input type="text" id="workExperience-4--jobTitle" name="jobTitle" />
        </div>
        <div data-automation-id="formField-startDate" data-fkit-id="workExperience-4--startDate">
          <fieldset>
            <legend><label>From*</label></legend>
            <div role="group" data-automation-id="dateInputWrapper">
              <input role="spinbutton" aria-label="Month" id="workExperience-4--startDate-dateSectionMonth-input" data-automation-id="dateSectionMonth-input" />
              <input role="spinbutton" aria-label="Year" id="workExperience-4--startDate-dateSectionYear-input" data-automation-id="dateSectionYear-input" />
            </div>
          </fieldset>
        </div>
        <div data-automation-id="formField-jobTitle" data-fkit-id="workExperience-16--jobTitle">
          <label for="workExperience-16--jobTitle">Job Title*</label>
          <input type="text" id="workExperience-16--jobTitle" name="jobTitle" />
        </div>
        <div data-automation-id="formField-degree" data-fkit-id="education-46--degree">
          <label for="education-46--degree">Degree*</label>
          <button aria-haspopup="listbox" type="button" id="education-46--degree" name="degree" aria-expanded="false">Select One</button>
          <input type="text" value="" />
        </div>
        <div data-automation-id="formField-fieldOfStudy" data-fkit-id="education-46--fieldOfStudy">
          <label for="education-46--fieldOfStudy">Field of Study</label>
          <div data-automation-id="multiSelectContainer">
            <div data-automation-id="monikerSearchBox">
              <input id="education-46--fieldOfStudy" data-uxi-widget-type="selectinput" data-automation-id="searchBox" placeholder="Search" />
            </div>
          </div>
        </div>
        <div data-automation-id="attachments-FileUpload">
          <button type="button" data-automation-id="select-files" id="resumeAttachments--attachments">Select files</button>
          <input data-automation-id="file-upload-input-ref" type="file" />
        </div>
      </div>
    `;

    // Wire Workday listbox portal for Degree
    const degBtn = document.getElementById("education-46--degree") as HTMLButtonElement;
    degBtn.addEventListener("click", () => {
      degBtn.setAttribute("aria-expanded", "true");
      const portal = document.createElement("ul");
      portal.id = "wd-deg-portal";
      portal.setAttribute("role", "listbox");
      portal.innerHTML = `<li role="option" data-value="Bachelor's Degree">Bachelor's Degree</li>`;
      portal.querySelector("li")!.addEventListener("click", (e) => {
        const li = e.currentTarget as HTMLElement;
        li.setAttribute("aria-selected", "true");
        degBtn.textContent = "Bachelor's Degree";
        degBtn.setAttribute("aria-expanded", "false");
      });
      document.body.appendChild(portal);
    });

    // Wire Workday searchable prompt portal for Field of Study
    const fosInput = document.getElementById("education-46--fieldOfStudy") as HTMLInputElement;
    fosInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        const promptList = document.createElement("div");
        promptList.id = "wd-fos-portal";
        promptList.innerHTML = `<div data-automation-id="promptOption" data-value="Computer Science">Computer Science</div>`;
        promptList.querySelector('[data-automation-id="promptOption"]')!.addEventListener("click", (ev) => {
          const opt = ev.currentTarget as HTMLElement;
          opt.setAttribute("aria-selected", "true");
          fosInput.value = "Computer Science";
        });
        document.body.appendChild(promptList);
      }
    });

    const fields = detectFormFields(
      document,
      "https://syneoshealth.wd12.myworkdayjobs.com/en-US/Syneos_Health_External_Site/job/IND-Hyderabad-Hybrid/Engineer--AI----Hyderabad_25115501/apply"
    );

    // Ghost <input type="text"> next to Degree listbox must NOT be detected as a duplicate
    const degreeFields = fields.filter((f) => f.label === "Degree");
    expect(degreeFields).toHaveLength(1);
    expect(degreeFields[0].tag).toBe("custom_select");
    expect(degreeFields[0].section_kind).toBe("education");
    expect(degreeFields[0].section_index).toBe(0);

    // Non-sequential fkit IDs (workExperience-4, workExperience-16) map to indices 0, 1
    const jobTitles = fields.filter((f) => f.label === "Job Title");
    expect(jobTitles).toHaveLength(2);
    expect(jobTitles[0].section_kind).toBe("experience");
    expect(jobTitles[0].section_index).toBe(0);
    expect(jobTitles[1].section_kind).toBe("experience");
    expect(jobTitles[1].section_index).toBe(1);

    // Date spinbuttons preserve parent group label
    const fromMonth = fields.find((f) => f.label === "From Month");
    const fromYear = fields.find((f) => f.label === "From Year");
    expect(fromMonth).toBeDefined();
    expect(fromYear).toBeDefined();
    expect(fromMonth!.section_kind).toBe("experience");
    expect(fromMonth!.section_index).toBe(0);

    // Resume file input resolved by adapter
    const resumeField = fields.find((f) => f.is_file_input);
    expect(resumeField?.label).toBe("Resume/CV");

    const fosField = fields.find((f) => f.label === "Field of Study")!;
    const report = await performAutofillAsync(document, [
      { field_id: jobTitles[0].field_id, value: "AI Engineer" },
      { field_id: jobTitles[1].field_id, value: "ML Intern" },
      { field_id: fromMonth!.field_id, value: "06" },
      { field_id: fromYear!.field_id, value: "2024" },
      { field_id: degreeFields[0].field_id, value: "B.Tech" },
      { field_id: fosField.field_id, value: "Computer Science" },
    ]);

    expect(report.filled).toHaveLength(6);
    expect(degBtn.textContent).toBe("Bachelor's Degree");
    expect(fosInput.value).toBe("Computer Science");
    expect((document.getElementById("workExperience-4--startDate-dateSectionMonth-input") as HTMLInputElement).value).toBe("06");
    expect((document.getElementById("workExperience-4--startDate-dateSectionYear-input") as HTMLInputElement).value).toBe("2024");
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

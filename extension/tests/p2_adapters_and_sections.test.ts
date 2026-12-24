import { describe, expect, it } from "vitest";
import { detectFormFields } from "../src/content/form-detector";

describe("P2: ATS adapters and repeatable education/employment sections", () => {
  it("extracts labels on Ashby and Lever forms", () => {
    document.body.innerHTML = `
      <form class="ashby-application-form">
        <div class="ashby-application-form-field-entry">
          <label>Full Name *</label>
          <input type="text" id="ashby-fn" />
        </div>
      </form>
    `;
    const ashbyFields = detectFormFields(document, "https://jobs.ashbyhq.com/acme/apply");
    expect(ashbyFields[0]?.label).toBe("Full Name");

    document.body.innerHTML = `
      <form>
        <div class="application-question">
          <div class="application-label">LinkedIn URL *</div>
          <input type="url" id="lever-li" />
        </div>
      </form>
    `;
    const leverFields = detectFormFields(document, "https://jobs.lever.co/acme/123/apply");
    expect(leverFields[0]?.label).toBe("LinkedIn URL");
  });

  it("extracts labels from SmartRecruiters open Shadow DOM spl-input", () => {
    document.body.innerHTML = `
      <oc-oneclick-form>
        <spl-input id="sr-host" label="Email *"></spl-input>
      </oc-oneclick-form>
    `;
    const host = document.getElementById("sr-host")!;
    const shadow = host.attachShadow({ mode: "open" });
    shadow.innerHTML = `<input type="email" />`;

    const fields = detectFormFields(document, "https://jobs.smartrecruiters.com/Acme/123");
    expect(fields.map((f) => f.label)).toContain("Email");
  });

  it("indexes repeated education and employment blocks cleanly", () => {
    document.body.innerHTML = `
      <form id="grnhse_app">
        <div id="education_section">
          <div class="education">
            <div class="field"><label>School</label><input type="text" id="edu-0" /></div>
          </div>
          <div class="education">
            <div class="field"><label>School</label><input type="text" id="edu-1" /></div>
          </div>
        </div>
        <div id="employment_section">
          <div class="employment">
            <div class="field"><label>Company</label><input type="text" id="emp-0" /></div>
          </div>
          <div class="employment">
            <div class="field"><label>Company</label><input type="text" id="emp-1" /></div>
          </div>
        </div>
      </form>
    `;

    const fields = detectFormFields(document, "https://boards.greenhouse.io/acme/jobs/1");
    const byId = Object.fromEntries(fields.map((f) => [f.field_id, f]));
    expect(byId["edu-0"].section_kind).toBe("education");
    expect(byId["edu-0"].section_index).toBe(0);
    expect(byId["edu-1"].section_kind).toBe("education");
    expect(byId["edu-1"].section_index).toBe(1);
    expect(byId["emp-0"].section_kind).toBe("experience");
    expect(byId["emp-0"].section_index).toBe(0);
    expect(byId["emp-1"].section_kind).toBe("experience");
    expect(byId["emp-1"].section_index).toBe(1);
  });
});

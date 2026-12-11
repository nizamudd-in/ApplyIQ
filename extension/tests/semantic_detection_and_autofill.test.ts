import { describe, expect, it } from "vitest";
import { performAutofill } from "../src/content/autofill-engine";
import { detectFormFields } from "../src/content/form-detector";

describe("Semantic Form Field Detection & Autofill Reliability", () => {
  it("resolves label[for], wrapping label, aria-labelledby, fieldset legend, and sibling labels", () => {
    document.body.innerHTML = `
      <form>
        <section>
          <h2>Personal Information</h2>
          <label for="f1">First Name *</label><input id="f1" type="text" required />
          <label>Last Name <input id="field-2" type="text" /></label>
          <span id="lbl-email">Email Address</span>
          <input id="mui-99" aria-labelledby="lbl-email" type="email" />
          <fieldset><legend>LinkedIn URL</legend><input id=":r1:" type="url" /></fieldset>
          <div class="row">
            <div class="col-label">GitHub URL</div>
            <div class="col-input"><input id="inputId" type="url" /></div>
          </div>
          <div class="row">
            <div class="col-label">Skills</div>
            <div class="col-input"><input id="inputId" type="text" /></div>
          </div>
        </section>
      </form>
    `;

    const fields = detectFormFields(document, "https://careers.zohorecruit.com/apply");
    expect(fields).toHaveLength(6);

    expect(fields[0].label).toBe("First Name");
    expect(fields[0].label_evidence).toBe("Associated HTML label");
    expect(fields[0].control_type).toBe("Text input");
    expect(fields[0].section_heading).toBe("Personal Information");

    expect(fields[1].label).toBe("Last Name");
    expect(fields[1].label_evidence).toBe("Wrapping HTML label");

    expect(fields[2].label).toBe("Email Address");
    expect(fields[2].label_evidence).toBe("ARIA labelledby");

    expect(fields[3].label).toBe("LinkedIn URL");
    expect(fields[3].label_evidence).toBe("Fieldset legend");

    // Repeated inputId disambiguated cleanly and stamped onto DOM
    expect(fields[4].label).toBe("GitHub URL");
    expect(fields[4].field_id).toBe("inputId");
    expect(fields[5].label).toBe("Skills");
    expect(fields[5].field_id).toBe("inputId__2");

    // Autofill targets each disambiguated inputId independently
    const report = performAutofill(document, [
      { field_id: "inputId", value: "https://github.com/alex" },
      { field_id: "inputId__2", value: "Python, TypeScript" },
    ]);
    expect(report.filled).toEqual(["inputId", "inputId__2"]);
    const inputs = document.querySelectorAll<HTMLInputElement>("input[id='inputId']");
    expect(inputs[0].value).toBe("https://github.com/alex");
    expect(inputs[1].value).toBe("Python, TypeScript");
  });

  it("supports Workday, Greenhouse, Lever, and lyte-dropdown custom controls", () => {
    document.body.innerHTML = `
      <form>
        <div data-automation-id="formField-legalName">
          <label>Full Name</label>
          <input id="wd-1" type="text" />
        </div>
        <div class="rec-form-row">
          <span class="rec-label">Country</span>
          <lyte-dropdown id="lyte-country">
            <lyte-drop-item>India</lyte-drop-item>
            <lyte-drop-item>United States</lyte-drop-item>
          </lyte-dropdown>
        </div>
      </form>
    `;

    const fields = detectFormFields(
      document,
      "https://acme.wd5.myworkdayjobs.com/en-US/Careers/apply"
    );
    expect(fields[0].label).toBe("Full Name");
    expect(fields[1].tag).toBe("custom_select");
    expect(fields[1].control_type).toBe("Custom dropdown");
    expect(fields[1].options).toEqual(["India", "United States"]);

    // Custom dropdown only clicks exact matching option
    const report = performAutofill(document, [
      { field_id: "wd-1", value: "Alex Rivera" },
      { field_id: "lyte-country", value: "India" },
    ]);
    expect(report.filled).toEqual(["wd-1", "lyte-country"]);
  });

  it("dispatches input and change events for framework-controlled inputs and verifies values", () => {
    document.body.innerHTML = `<label for="rc">Current Company</label><input id="rc" type="text" />`;
    const input = document.getElementById("rc") as HTMLInputElement;
    let inputFired = 0;
    let changeFired = 0;
    input.addEventListener("input", () => inputFired++);
    input.addEventListener("change", () => changeFired++);

    const report = performAutofill(document, [{ field_id: "rc", value: "Acme AI" }]);
    expect(report.filled).toEqual(["rc"]);
    expect(input.value).toBe("Acme AI");
    expect(inputFired).toBe(1);
    expect(changeFired).toBe(1);
  });
});

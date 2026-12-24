import { describe, expect, it } from "vitest";
import { performAutofill, performAutofillAsync } from "../src/content/autofill-engine";
import { detectFormFields } from "../src/content/form-detector";

describe("Universal form & Google Forms detection and autofill", () => {
  it("detects and fills Google Forms checkbox list, radiogroup, ignores Other response, and fills contenteditable", () => {
    document.body.innerHTML = `
      <form>
        <div role="listitem">
          <div role="heading" id="h-skills">Skills Used in Internship *</div>
          <div role="list" aria-labelledby="h-skills">
            <div role="checkbox" aria-checked="false" data-value="HTML, CSS">HTML, CSS</div>
            <div role="checkbox" aria-checked="false" data-value="React JS">React JS</div>
            <div role="checkbox" aria-checked="false" data-value="Python">Python</div>
            <div role="checkbox" aria-checked="false" data-value="SQL">SQL</div>
            <input type="text" aria-label="Other response" />
          </div>
        </div>

        <div role="listitem">
          <div role="heading" id="h-reloc">Work Mode *</div>
          <div role="radiogroup" aria-labelledby="h-reloc">
            <div role="radio" aria-checked="false" data-value="Remote">Remote</div>
            <div role="radio" aria-checked="false" data-value="Hybrid">Hybrid</div>
          </div>
        </div>

        <div>
          <label id="h-bio">Tell us about yourself</label>
          <div contenteditable="true" role="textbox" aria-labelledby="h-bio"></div>
        </div>
      </form>
    `;

    // Toggle aria-checked on click like Google Forms does
    document.querySelectorAll("[role='checkbox'], [role='radio']").forEach((el) => {
      el.addEventListener("click", () => {
        const cur = el.getAttribute("aria-checked") === "true";
        el.setAttribute("aria-checked", cur ? "false" : "true");
      });
    });

    const fields = detectFormFields(document, "https://docs.google.com/forms/d/e/test/formResponse");
    const labels = fields.map((f) => f.label);

    expect(labels).toContain("Skills Used in Internship");
    expect(labels).toContain("Work Mode");
    expect(labels).toContain("Tell us about yourself");
    expect(labels).not.toContain("Other response");

    const skillsField = fields.find((f) => f.label === "Skills Used in Internship")!;
    expect(skillsField.tag).toBe("checkbox_group");
    expect(skillsField.options).toEqual(["HTML, CSS", "React JS", "Python", "SQL"]);

    const modeField = fields.find((f) => f.label === "Work Mode")!;
    expect(modeField.tag).toBe("radio_group");
    expect(modeField.options).toEqual(["Remote", "Hybrid"]);

    const bioField = fields.find((f) => f.label === "Tell us about yourself")!;
    expect(bioField.tag).toBe("textarea");

    const report = performAutofill(document, [
      { field_id: skillsField.field_id, value: "React JS, Python, SQL" },
      { field_id: modeField.field_id, value: "Remote" },
      { field_id: bioField.field_id, value: "Built FastAPI and React applications." },
    ]);

    expect(report.filled).toEqual([
      skillsField.field_id,
      modeField.field_id,
      bioField.field_id,
    ]);
    expect(report.failed).toEqual([]);
    expect(
      document.querySelector("[data-value='React JS']")!.getAttribute("aria-checked")
    ).toBe("true");
    expect(
      document.querySelector("[data-value='Python']")!.getAttribute("aria-checked")
    ).toBe("true");
    expect(
      document.querySelector("[data-value='HTML, CSS']")!.getAttribute("aria-checked")
    ).toBe("false");
    expect(
      document.querySelector("[data-value='Remote']")!.getAttribute("aria-checked")
    ).toBe("true");
    expect(document.querySelector("[contenteditable='true']")!.textContent).toBe(
      "Built FastAPI and React applications."
    );
  });

  it("opens and selects portal-rendered custom dropdowns and native radio/checkbox groups", async () => {
    document.body.innerHTML = `
      <form>
        <div>
          <span id="lbl-country">Country</span>
          <div role="listbox" aria-labelledby="lbl-country" id="custom-country">
            <span>Choose</span>
          </div>
        </div>
        <fieldset>
          <legend>Preferred Stack</legend>
          <label><input type="checkbox" name="stack" value="py" /> Python</label>
          <label><input type="checkbox" name="stack" value="ts" /> TypeScript</label>
        </fieldset>
        <fieldset>
          <legend>Notice Period</legend>
          <label><input type="radio" name="notice" value="immediate" /> Immediate</label>
          <label><input type="radio" name="notice" value="30d" /> 30 Days</label>
        </fieldset>
      </form>
    `;

    let selectedPortal = "";
    const customBox = document.getElementById("custom-country")!;
    customBox.addEventListener("click", () => {
      const portal = document.createElement("div");
      portal.innerHTML = `
        <div role="option" data-value="India">India</div>
        <div role="option" data-value="Canada">Canada</div>
      `;
      portal.querySelectorAll("[role='option']").forEach((opt) => {
        opt.addEventListener("click", () => {
          selectedPortal = opt.getAttribute("data-value") || "";
        });
      });
      document.body.appendChild(portal);
    });

    const fields = detectFormFields(document);
    const countryField = fields.find((f) => f.label === "Country")!;
    const stackField = fields.find((f) => f.label === "Preferred Stack")!;
    const noticeField = fields.find((f) => f.label === "Notice Period")!;

    const report = await performAutofillAsync(document, [
      { field_id: countryField.field_id, value: "India" },
      { field_id: stackField.field_id, value: "Python, TypeScript" },
      { field_id: noticeField.field_id, value: "Immediate" },
    ]);

    expect(report.filled).toEqual([
      countryField.field_id,
      stackField.field_id,
      noticeField.field_id,
    ]);
    expect(selectedPortal).toBe("India");
    expect(
      (document.querySelector("input[name='stack'][value='py']") as HTMLInputElement).checked
    ).toBe(true);
    expect(
      (document.querySelector("input[name='stack'][value='ts']") as HTMLInputElement).checked
    ).toBe(true);
    expect(
      (document.querySelector("input[name='notice'][value='immediate']") as HTMLInputElement)
        .checked
    ).toBe(true);
  });
});

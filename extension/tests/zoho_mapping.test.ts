import fs from "fs";
import path from "path";
import { describe, expect, it } from "vitest";
import { performAutofill } from "../src/content/autofill-engine";
import { detectFormFields } from "../src/content/form-detector";

describe("Zoho Recruit form detection, grouped controls, and safe autofill", () => {
  it("detects Zoho Recruit labels without for= attributes and separates grouped controls", () => {
    const html = fs.readFileSync(
      path.resolve(__dirname, "../../frontend/public/mock-zoho-recruit.html"),
      "utf-8"
    );
    document.documentElement.innerHTML = html;

    const fields = detectFormFields(document, "https://careers.zohorecruit.com/jobs/123");
    const byId = Object.fromEntries(fields.map((f) => [f.field_id, f]));

    // Salutation is kept separate from First Name
    expect(byId["rec-form_45468000000003148"].label).toBe("Salutation");
    expect(byId["rec-form_45468000000003148"].group_role).toBe("salutation");
    expect(byId["rec-form_45468000000003149"].label).toBe("First Name");
    expect(byId["rec-form_45468000000003149"].group_role).toBe("primary");
    expect(byId["rec-form_45468000000003149"].required).toBe(true);

    // Last Name, Email, Current Company, Degree
    expect(byId["rec-form_45468000000003151"].label).toBe("Last Name");
    expect(byId["rec-form_45468000000003155"].label).toBe("Email");
    expect(byId["rec-form_45468000000003161"].label).toBe("Current Company");
    expect(byId["custom-degree-combo"].tag).toBe("custom_select");
    expect(byId["custom-degree-combo"].label).toBe("Degree");

    // Country Code is kept separate from Mobile
    expect(byId["rec-form_45468000000003160"].label).toBe("Country Code");
    expect(byId["rec-form_45468000000003160"].group_role).toBe("country_code");
    expect(byId["inputId"].label).toBe("Mobile");
    expect(byId["inputId"].group_role).toBe("primary");

    // CAPTCHA and hidden fields are ignored
    expect(byId["captcha_input"]).toBeUndefined();
    expect(byId["hidden_zoho"]).toBeUndefined();
  });

  it("preserves existing form values unless replaceExisting is explicitly approved", () => {
    document.body.innerHTML = `
      <form>
        <label>First Name <input id="fn" value="ExistingUser" /></label>
        <label>Last Name <input id="ln" value="" /></label>
      </form>
    `;

    const report = performAutofill(document, [
      { field_id: "fn", value: "Alex" },
      { field_id: "ln", value: "Rivera" },
    ]);
    expect(report.skipped).toEqual(["fn"]);
    expect(report.filled).toEqual(["ln"]);
    expect((document.getElementById("fn") as HTMLInputElement).value).toBe("ExistingUser");
    expect((document.getElementById("ln") as HTMLInputElement).value).toBe("Rivera");
  });

  it("ignores autocomplete=false, -None-, (+91), and currency tokens in Zoho Recruit rows", () => {
    document.body.innerHTML = `
      <form>
        <div class="rec-form-row">
          <span class="rec-label">First Name *</span>
          <input id="rec-form_44607000000003149" type="text" autocomplete="false" />
        </div>
        <div class="rec-form-row">
          <span class="rec-label">Salutation</span>
          <lyte-dropdown>
            <span class="lyteDummyEvent"><span>-None-</span></span>
            <lyte-drop-item>Mr.</lyte-drop-item>
            <lyte-drop-item>Ms.</lyte-drop-item>
          </lyte-dropdown>
        </div>
        <div class="rec-form-row">
          <span class="rec-label">Current CTC</span>
          <span>₹</span>
          <input id="rec-form_44607000000003197" type="text" autocomplete="false" />
        </div>
      </form>
    `;

    const fields = detectFormFields(document, "https://careers.zohorecruit.com/apply");
    const labels = fields.map((f) => f.label);
    expect(labels).toEqual(["First Name", "Salutation", "Current CTC"]);
    expect(labels).not.toContain("false");
    expect(labels).not.toContain("-None-");
    expect(labels).not.toContain("₹");
  });
});

import { describe, expect, it } from "vitest";
import { performAutofillAsync } from "../src/content/autofill-engine";
import { detectFormFields } from "../src/content/form-detector";

describe("P0: Shadow DOM detection and peripheral noise filtering", () => {
  it("detects and autofills inputs inside open Shadow DOM", async () => {
    document.body.innerHTML = `<div id="shadow-host"></div>`;
    const host = document.getElementById("shadow-host")!;
    const shadow = host.attachShadow({ mode: "open" });
    shadow.innerHTML = `
      <form>
        <label for="shadow-email">Email Address</label>
        <input id="shadow-email" type="email" name="email" />
      </form>
    `;

    const fields = detectFormFields(document, "https://jobs.smartrecruiters.com/apply");
    expect(fields.map((f) => f.label)).toContain("Email Address");
    const emailField = fields.find((f) => f.label === "Email Address")!;

    const report = await performAutofillAsync(document, [
      { field_id: emailField.field_id, value: "nizam@example.com" },
    ]);
    expect(report.filled).toContain(emailField.field_id);
    const inp = shadow.getElementById("shadow-email") as HTMLInputElement;
    expect(inp.value).toBe("nizam@example.com");
  });

  it("ignores nav search, footer newsletter, and chat widget inputs while keeping form fields", () => {
    document.body.innerHTML = `
      <header role="banner">
        <nav role="navigation">
          <input type="search" placeholder="Search jobs" />
        </nav>
      </header>
      <main>
        <form>
          <label for="cand-name">Full Name</label>
          <input id="cand-name" type="text" />
        </form>
      </main>
      <div id="intercom-container">
        <input type="text" placeholder="Ask support..." />
      </div>
      <footer role="contentinfo">
        <input type="email" placeholder="Subscribe to newsletter" />
      </footer>
    `;

    const fields = detectFormFields(document, "https://careers.example.com/apply");
    expect(fields).toHaveLength(1);
    expect(fields[0].label).toBe("Full Name");
  });
});

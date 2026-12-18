import { describe, expect, it } from "vitest";
import { performAutofillAsync } from "../src/content/autofill-engine";

describe("Universal Web Form Selection & Verification", () => {
  it("excludes disabled and placeholder options in native <select>", async () => {
    document.body.innerHTML = `
      <select id="loc">
        <option value="">Select...</option>
        <option value="trento" disabled>Trento</option>
        <option value="milan">Milan</option>
      </select>
    `;

    // Should NOT select disabled "Trento"
    const r1 = await performAutofillAsync(document, [{ field_id: "loc", value: "Trento" }]);
    expect(r1.failed).toEqual(["loc"]);
    expect((document.getElementById("loc") as HTMLSelectElement).value).toBe("");

    // Should select enabled "Milan"
    const r2 = await performAutofillAsync(document, [{ field_id: "loc", value: "Milan" }]);
    expect(r2.filled).toEqual(["loc"]);
    expect((document.getElementById("loc") as HTMLSelectElement).value).toBe("milan");
  });

  it("ignores aria-disabled options and retries custom combobox if first click does not commit", async () => {
    document.body.innerHTML = `
      <div>
        <div id="deg-combo" role="combobox" aria-controls="deg-list" aria-expanded="false">Select...</div>
        <ul id="deg-list" role="listbox">
          <li id="opt-disabled" role="option" aria-disabled="true" aria-selected="false">BSc</li>
          <li id="opt-ok" role="option" aria-selected="false">MSc</li>
        </ul>
      </div>
    `;

    let clicks = 0;
    const okOpt = document.getElementById("opt-ok")!;
    okOpt.addEventListener("click", () => {
      clicks++;
      if (clicks >= 2) {
        okOpt.setAttribute("aria-selected", "true");
      } else {
        okOpt.setAttribute("aria-selected", "false");
      }
    });

    const report = await performAutofillAsync(document, [{ field_id: "deg-combo", value: "MSc" }]);
    expect(report.filled).toEqual(["deg-combo"]);
    expect(clicks).toBe(2);
    expect(okOpt.getAttribute("aria-selected")).toBe("true");
  });

  it("reverts unaccepted search text when no matching async combobox option exists", async () => {
    document.body.innerHTML = `
      <div>
        <input id="uni-combo" role="combobox" aria-controls="uni-list" value="" />
        <ul id="uni-list" role="listbox">
          <li role="option">MIT</li>
        </ul>
      </div>
    `;

    const report = await performAutofillAsync(document, [
      { field_id: "uni-combo", value: "Unknown University" },
    ]);
    expect(report.skipped).toEqual(["uni-combo"]);
    expect((document.getElementById("uni-combo") as HTMLInputElement).value).toBe("");
  });

  it("falls back to Escape + ArrowDown + Enter when click is intercepted", async () => {
    document.body.innerHTML = `
      <div>
        <input id="kb-combo" role="combobox" aria-controls="kb-list" aria-expanded="false" value="" />
        <ul id="kb-list" role="listbox">
          <li id="kb-opt-0" role="option" aria-selected="false">Go</li>
          <li id="kb-opt-1" role="option" aria-selected="false">Python</li>
        </ul>
      </div>
    `;
    const combo = document.getElementById("kb-combo") as HTMLInputElement;
    const opt1 = document.getElementById("kb-opt-1")!;
    combo.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        opt1.setAttribute("aria-selected", "true");
        combo.value = "Python";
      }
    });

    const report = await performAutofillAsync(document, [{ field_id: "kb-combo", value: "Python" }]);
    expect(report.filled).toEqual(["kb-combo"]);
    expect(combo.value).toBe("Python");
    expect(opt1.getAttribute("aria-selected")).toBe("true");
  });
});

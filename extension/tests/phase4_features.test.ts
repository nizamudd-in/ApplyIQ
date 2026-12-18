import { describe, expect, it } from "vitest";
import { performAutofillAsync } from "../src/content/autofill-engine";
import {
  computeFieldSignature,
  loadFieldMemory,
  saveFieldMemoryEntry,
} from "../src/sidepanel/field-memory";
import type { StorageAreaLike } from "../src/sidepanel/panel-state";

describe("Phase 4: Virtualized scroll, date formatting, conditional follow-up & field memory", () => {
  it("scrolls virtualized listbox to find and select an offscreen option", async () => {
    document.body.innerHTML = `
      <div>
        <div id="city-combo" role="combobox" aria-controls="virt-menu" aria-expanded="false">Select...</div>
        <ul id="virt-menu" role="listbox">
          <li role="option" aria-selected="false">Austin</li>
        </ul>
      </div>
    `;
    const menu = document.getElementById("virt-menu")!;
    Object.defineProperty(menu, "scrollHeight", { value: 600, configurable: true });
    Object.defineProperty(menu, "clientHeight", { value: 150, configurable: true });
    let currentScroll = 0;
    Object.defineProperty(menu, "scrollTop", {
      get: () => currentScroll,
      set: (v: number) => {
        currentScroll = v;
        if (v >= 150 && !menu.querySelector('[data-value="Zurich"]')) {
          const li = document.createElement("li");
          li.setAttribute("role", "option");
          li.setAttribute("data-value", "Zurich");
          li.setAttribute("aria-selected", "false");
          li.textContent = "Zurich";
          li.addEventListener("click", () => li.setAttribute("aria-selected", "true"));
          menu.appendChild(li);
        }
      },
      configurable: true,
    });

    const report = await performAutofillAsync(document, [{ field_id: "city-combo", value: "Zurich" }]);
    expect(report.filled).toEqual(["city-combo"]);
    expect(menu.querySelector('[data-value="Zurich"]')?.getAttribute("aria-selected")).toBe("true");
  });

  it("formats dates for native date inputs and explicit placeholder formats", async () => {
    document.body.innerHTML = `
      <input id="grad-date" type="date" />
      <input id="start-us" type="text" placeholder="MM/DD/YYYY" />
    `;
    const report = await performAutofillAsync(document, [
      { field_id: "grad-date", value: "2028-03" },
      { field_id: "start-us", value: "2026-05-15" },
    ]);
    expect(report.filled).toEqual(["grad-date", "start-us"]);
    expect((document.getElementById("grad-date") as HTMLInputElement).value).toBe("2028-03-01");
    expect((document.getElementById("start-us") as HTMLInputElement).value).toBe("05/15/2026");
  });

  it("detects newly revealed conditional fields after autofill", async () => {
    document.body.innerHTML = `
      <div id="reloc-grp" role="radiogroup">
        <div role="radio" aria-checked="false">Yes</div>
        <div role="radio" aria-checked="false">No</div>
      </div>
      <div id="conditional-slot"></div>
    `;
    const yesBtn = document.querySelector("[role='radio']")!;
    yesBtn.addEventListener("click", () => {
      document.getElementById("conditional-slot")!.innerHTML = `
        <label for="reloc-city">Preferred Relocation City</label>
        <input id="reloc-city" type="text" />
      `;
    });

    const report = await performAutofillAsync(document, [{ field_id: "reloc-grp", value: "Yes" }]);
    expect(report.filled).toEqual(["reloc-grp"]);
    expect(report.newly_revealed_fields?.map((f) => f.label)).toContain("Preferred Relocation City");
  });

  it("saves and recalls user-edited field values by normalized signature", async () => {
    const store: Record<string, unknown> = {};
    const mockStorage: StorageAreaLike = {
      async get(keys) {
        const k = Array.isArray(keys) ? keys[0] : keys;
        return { [k]: store[k] };
      },
      async set(items) {
        Object.assign(store, items);
      },
      async remove(keys) {
        const k = Array.isArray(keys) ? keys[0] : keys;
        delete store[k];
      },
    };

    const sig = computeFieldSignature({
      label: "Current CTC *",
      placeholder: "Enter amount",
      control_type: "Text input",
    });
    expect(sig).toBe("current ctc|enter amount|text input");

    await saveFieldMemoryEntry(sig, "600000", mockStorage);
    const loaded = await loadFieldMemory(mockStorage);
    expect(loaded[sig]?.value).toBe("600000");
  });
});

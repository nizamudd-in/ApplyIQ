import fs from "fs";
import path from "path";
import { describe, expect, it, vi } from "vitest";
import type { PageExtractionResult } from "../src/shared/schemas";
import {
  createEmptyTabState,
  loadTabPanelState,
  mergeExtractionIntoTabState,
  removeTabPanelState,
  saveTabPanelState,
  type StorageAreaLike,
} from "../src/sidepanel/panel-state";
import { attachSpaAndMutationObserver } from "../src/content/content-script";

function createMemoryStorage(): StorageAreaLike {
  const store = new Map<string, unknown>();
  return {
    async get(keys) {
      const list = Array.isArray(keys) ? keys : [keys];
      const out: Record<string, unknown> = {};
      for (const k of list) {
        if (store.has(k)) out[k] = store.get(k);
      }
      return out;
    },
    async set(items) {
      for (const [k, v] of Object.entries(items)) {
        store.set(k, structuredClone(v));
      }
    },
    async remove(keys) {
      const list = Array.isArray(keys) ? keys : [keys];
      for (const k of list) store.delete(k);
    },
  };
}

function makeExtraction(overrides: Partial<PageExtractionResult["job"]> = {}): PageExtractionResult {
  return {
    job: {
      page_url: "https://jobs.example.com/roles/123",
      page_title: "Backend Engineer - Example",
      job_title: "Backend Engineer",
      company_name: "Example Corp",
      location: "Remote",
      employment_type: "Full-time",
      work_mode: "Remote",
      salary: "",
      experience_requirements: "3+ years",
      application_url: "https://jobs.example.com/roles/123/apply",
      job_description: "We are hiring a Backend Engineer to build reliable APIs and distributed systems.",
      responsibilities: ["Build APIs"],
      required_skills: ["Python", "TypeScript"],
      preferred_skills: [],
      qualifications: [],
      extraction_source: "json_ld",
      extraction_strategy: "json_ld",
      extraction_confidence: 0.92,
      completeness_score: 0.88,
      source_reliability: 0.95,
      jd_status: "EXTRACTED",
      extraction_timestamp: "2026-12-16T00:00:00Z",
      original_source_url: "https://jobs.example.com/roles/123",
      field_evidence: {},
      ...overrides,
    },
    fields: [],
    warnings: [],
  };
}

describe("Persistent Side Panel architecture & tab state", () => {
  it("configures MV3 manifest with sidePanel and no temporary default_popup", () => {
    const manifestRaw = fs.readFileSync(
      path.resolve(__dirname, "../manifest.json"),
      "utf-8"
    );
    const manifest = JSON.parse(manifestRaw) as {
      permissions: string[];
      side_panel?: { default_path?: string };
      action?: { default_popup?: string; default_title?: string };
    };

    expect(manifest.permissions).toContain("sidePanel");
    expect(manifest.permissions).toContain("tabs");
    expect(manifest.side_panel?.default_path).toBe("src/sidepanel/sidepanel.html");
    expect(manifest.action?.default_popup).toBeUndefined();
  });

  it("sets openPanelOnActionClick: true in service worker", async () => {
    const setPanelBehavior = vi.fn().mockResolvedValue(undefined);
    (globalThis as unknown as { chrome: unknown }).chrome = {
      sidePanel: { setPanelBehavior },
      runtime: {
        onInstalled: { addListener: vi.fn() },
        onStartup: { addListener: vi.fn() },
        onMessage: { addListener: vi.fn() },
      },
      tabs: { onRemoved: { addListener: vi.fn() } },
    };

    const sw = await import("../src/background/service-worker");
    sw.configureSidePanelBehavior();
    expect(setPanelBehavior).toHaveBeenCalledWith({ openPanelOnActionClick: true });
  });

  it("isolates application state between tabs and preserves user edits across reloads", async () => {
    const storage = createMemoryStorage();

    const tab1 = createEmptyTabState(101, "https://jobs.example.com/1", "Job 1");
    tab1.currentPrepId = "prep-101";
    tab1.manualJdText = "Custom edited JD for tab 101";
    tab1.fieldEdits = {
      full_name: { value: "Jane Doe", skip: false },
      work_auth: { value: "Authorized", skip: false, manualAssign: "skills" },
    };
    tab1.autofillReportText = "Filled: 5, Skipped: 0, Failed: 0";

    const tab2 = createEmptyTabState(202, "https://jobs.example.com/2", "Job 2");
    tab2.currentPrepId = "prep-202";
    tab2.manualJdText = "Different JD for tab 202";

    await saveTabPanelState(tab1, storage);
    await saveTabPanelState(tab2, storage);

    const loaded1 = await loadTabPanelState(101, storage);
    const loaded2 = await loadTabPanelState(202, storage);

    expect(loaded1?.currentPrepId).toBe("prep-101");
    expect(loaded1?.fieldEdits.full_name?.value).toBe("Jane Doe");
    expect(loaded1?.fieldEdits.work_auth?.manualAssign).toBe("skills");
    expect(loaded1?.autofillReportText).toBe("Filled: 5, Skipped: 0, Failed: 0");

    expect(loaded2?.currentPrepId).toBe("prep-202");
    expect(loaded2?.fieldEdits).toEqual({});

    await removeTabPanelState(101, storage);
    expect(await loadTabPanelState(101, storage)).toBeNull();
    expect((await loadTabPanelState(202, storage))?.currentPrepId).toBe("prep-202");
  });

  it("preserves extracted JD, preparation, and user edits across SPA step changes", () => {
    const initial = createEmptyTabState(303, "https://jobs.example.com/roles/123", "Backend Engineer");
    initial.lastExtraction = makeExtraction();
    initial.currentPrepId = "prep-303";
    initial.manualJdText = "User-refined JD text";
    initial.fieldEdits = { email: { value: "user@example.com", skip: false } };
    initial.autofillReportText = "Filled: 3";

    // Step 2 of application form has no JD on the page (jd_status: NOT_FOUND)
    const step2Extraction = makeExtraction({
      page_url: "https://jobs.example.com/roles/123/apply/step-2",
      page_title: "Step 2 - Application",
      job_description: "",
      jd_status: "NOT_FOUND",
      extraction_confidence: 0,
    });

    const merged = mergeExtractionIntoTabState(initial, step2Extraction);
    expect(merged.lastUrl).toBe("https://jobs.example.com/roles/123/apply/step-2");
    expect(merged.lastExtraction?.job.jd_status).toBe("EXTRACTED");
    expect(merged.lastExtraction?.job.job_description).toContain("Backend Engineer");
    expect(merged.currentPrepId).toBe("prep-303");
    expect(merged.manualJdText).toBe("User-refined JD text");
    expect(merged.fieldEdits.email?.value).toBe("user@example.com");
    expect(merged.autofillReportText).toBe("Filled: 3");
  });

  it("never registers auto-close handlers on blur, scroll, or webpage interactions", () => {
    const sidepanelTs = fs.readFileSync(
      path.resolve(__dirname, "../src/sidepanel/sidepanel.ts"),
      "utf-8"
    );
    const closeMatches = sidepanelTs.match(/window\.close\s*\(/g) ?? [];
    expect(closeMatches.length).toBe(1);
    expect(sidepanelTs).toContain("closePanelBtn.addEventListener(\"click\"");
    expect(sidepanelTs).not.toMatch(/addEventListener\(\s*["'](blur|focusout|visibilitychange)["']/);
  });

  it("keeps side panel open through scroll, inputs, dropdowns, file upload, and DOM mutations", async () => {
    vi.useFakeTimers();
    const closeSpy = vi.spyOn(window, "close").mockImplementation(() => {});

    document.body.innerHTML = `
      <form id="app-form">
        <input id="name" type="text" />
        <select id="country"><option value="US">US</option><option value="CA">CA</option></select>
        <input id="agree" type="checkbox" />
        <input id="resume" type="file" />
      </form>
    `;

    const detach = attachSpaAndMutationObserver(() => {});

    window.dispatchEvent(new Event("scroll"));
    window.dispatchEvent(new Event("blur"));
    document.dispatchEvent(new Event("visibilitychange"));
    const nameInput = document.getElementById("name") as HTMLInputElement;
    nameInput.focus();
    nameInput.value = "Alex";
    nameInput.dispatchEvent(new Event("input", { bubbles: true }));
    nameInput.blur();

    const select = document.getElementById("country") as HTMLSelectElement;
    select.value = "CA";
    select.dispatchEvent(new Event("change", { bubbles: true }));

    const checkbox = document.getElementById("agree") as HTMLInputElement;
    checkbox.checked = true;
    checkbox.dispatchEvent(new Event("change", { bubbles: true }));

    const fileInput = document.getElementById("resume") as HTMLInputElement;
    fileInput.dispatchEvent(new Event("change", { bubbles: true }));

    const dynamicSection = document.createElement("div");
    dynamicSection.innerHTML = `<input id="dyn" type="text" />`;
    document.getElementById("app-form")!.appendChild(dynamicSection);

    await vi.advanceTimersByTimeAsync(400);
    expect(closeSpy).not.toHaveBeenCalled();

    detach();
    closeSpy.mockRestore();
    vi.useRealTimers();
  });
});

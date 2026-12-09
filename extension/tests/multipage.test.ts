import { describe, expect, it, vi } from "vitest";
import { attachSpaAndMutationObserver } from "../src/content/content-script";

describe("SPA navigation and dynamic form mutation detection", () => {
  it("re-scans on history.pushState and dynamic DOM form injection without full reload", async () => {
    vi.useFakeTimers();
    document.body.innerHTML = `<main><h1>Software Engineer</h1><p>Initial view</p></main>`;

    const updates: Array<{ url: string; fieldCount: number }> = [];
    const detach = attachSpaAndMutationObserver((res) => {
      updates.push({ url: res.job.page_url, fieldCount: res.fields.length });
    });

    // Simulate SPA navigation to /apply and dynamic form rendering
    history.pushState({}, "", "/apply");
    const form = document.createElement("form");
    form.innerHTML = `
      <label for="spa_name">Full Name</label>
      <input id="spa_name" name="spa_name" type="text" required />
      <label for="spa_email">Email</label>
      <input id="spa_email" name="spa_email" type="email" required />
    `;
    document.body.appendChild(form);

    await vi.advanceTimersByTimeAsync(350);

    expect(updates.length).toBeGreaterThanOrEqual(1);
    const latest = updates[updates.length - 1];
    expect(latest.url).toContain("/apply");
    expect(latest.fieldCount).toBe(2);

    detach();
    vi.useRealTimers();
  });
});

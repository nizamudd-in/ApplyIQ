import { deepQueryAll, deepQueryOne } from "./form-detector";

const PLACEHOLDER_OPTIONS = new Set(["choose", "-none-", "none", "-- select --", "select"]);

export function normalizeChoiceText(raw: string | null | undefined): string {
  return (raw || "").replace(/\s+/g, " ").replace(/[\s*:]+$/, "").trim().toLowerCase();
}

export function optionText(el: Element, doc: Document): string {
  const dv = el.getAttribute("data-value");
  if (dv) return normalizeChoiceText(dv);
  const al = el.getAttribute("aria-label");
  if (al) return normalizeChoiceText(al);
  const id = el.getAttribute("id");
  if (id) {
    const lbl = doc.querySelector(`label[for="${id.replace(/["\\]/g, "\\$&")}"]`);
    if (lbl?.textContent) return normalizeChoiceText(lbl.textContent);
  }
  const wrap = el.closest("label");
  if (wrap?.textContent) return normalizeChoiceText(wrap.textContent);
  return normalizeChoiceText(el.textContent);
}

function escapeRegExp(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function hasSafeTokenOverlap(a: string, b: string): boolean {
  if (!a || !b) return false;
  if (a === b) return true;
  // Prevent "male" matching "female" or short tokens matching unrelated words
  if ((a === "male" && b.includes("female")) || (b === "male" && a.includes("female"))) {
    return false;
  }
  const shorter = a.length <= b.length ? a : b;
  const longer = a.length <= b.length ? b : a;
  const boundaryRe = new RegExp(`\\b${escapeRegExp(shorter)}\\b`, "i");
  if (boundaryRe.test(longer)) return true;
  return shorter.length >= 4 && longer.includes(shorter);
}

export function findMatchingOption<T extends Element>(
  candidates: T[],
  target: string,
  doc: Document
): T | undefined {
  const targetNorm = normalizeChoiceText(target);
  if (!targetNorm) return undefined;
  const exact = candidates.find((c) => optionText(c, doc) === targetNorm);
  if (exact) return exact;
  return candidates.find((c) => hasSafeTokenOverlap(optionText(c, doc), targetNorm));
}

function clickElementSequence(el: HTMLElement): void {
  try {
    el.dispatchEvent(new MouseEvent("pointerdown", { bubbles: true, cancelable: true }));
  } catch {
    // ignore in minimal DOM environments
  }
  el.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true }));
  el.dispatchEvent(new MouseEvent("mouseup", { bubbles: true, cancelable: true }));
  el.click();
}

function collectScopedOptions(doc: Document, control: HTMLElement): HTMLElement[] {
  const optSelector =
    "[role='option'], [role='menuitem'], li[data-value], lyte-drop-item, [class*='-option']";
  const controlledIds = [
    control.getAttribute("aria-controls"),
    control.getAttribute("aria-owns"),
  ]
    .filter((v): v is string => Boolean(v))
    .flatMap((v) => v.trim().split(/\s+/));

  for (const cid of controlledIds) {
    const escaped = cid.replace(/["\\]/g, "\\$&");
    const container = deepQueryOne<HTMLElement>(doc, `[id="${escaped}"]`);
    if (container) {
      const scoped = deepQueryAll<HTMLElement>(container, optSelector).filter((o) => {
        const txt = optionText(o, doc);
        return Boolean(txt) && !PLACEHOLDER_OPTIONS.has(txt);
      });
      if (scoped.length > 0) return scoped;
    }
  }

  return deepQueryAll<HTMLElement>(doc, optSelector).filter((o) => {
    const txt = optionText(o, doc);
    return Boolean(txt) && !PLACEHOLDER_OPTIONS.has(txt);
  });
}

export async function fillCustomComboboxOrDropdown(
  doc: Document,
  control: HTMLElement,
  value: string,
  setNativeValueFn: (
    el: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement,
    val: string
  ) => void
): Promise<"filled" | "skipped" | "failed"> {
  // 1. Check inline options already inside the control
  const inlineOpts = Array.from(
    control.querySelectorAll<HTMLElement>(
      "[role='option'], option, li, lyte-drop-item, [data-value]"
    )
  ).filter((o) => {
    const txt = optionText(o, doc);
    return Boolean(txt) && !PLACEHOLDER_OPTIONS.has(txt);
  });
  if (inlineOpts.length > 0) {
    const inlineMatch = findMatchingOption(inlineOpts, value, doc);
    if (inlineMatch) {
      clickElementSequence(inlineMatch);
      return "filled";
    }
  }

  // 2. Open trigger if needed
  const trigger =
    control.querySelector<HTMLElement>("[class*='-indicators'], button[aria-haspopup]") ||
    control;
  clickElementSequence(trigger);
  if (control.getAttribute("aria-expanded") === "false") {
    control.dispatchEvent(
      new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true, cancelable: true })
    );
  }

  // 3. If searchable combobox input exists, type the query to filter async/large lists
  const searchInput =
    control instanceof HTMLInputElement
      ? control
      : control.querySelector<HTMLInputElement>("input:not([type='hidden'])");
  if (searchInput) {
    searchInput.focus();
    setNativeValueFn(searchInput, value);
  }

  // 4. Wait/poll briefly for portal or async options to render
  let portalOpts: HTMLElement[] = [];
  for (let attempt = 0; attempt < 6; attempt++) {
    portalOpts = collectScopedOptions(doc, control);
    if (portalOpts.length > 0) break;
    await new Promise((r) => setTimeout(r, 45));
  }

  const match = findMatchingOption(portalOpts, value, doc);
  if (!match) return "skipped";

  clickElementSequence(match);
  control.dispatchEvent(new Event("blur", { bubbles: true }));
  return "filled";
}

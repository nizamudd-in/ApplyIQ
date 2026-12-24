import { deepQueryAll, deepQueryOne } from "./form-detector";

const PLACEHOLDER_OPTIONS = new Set([
  "choose",
  "-none-",
  "none",
  "-- select --",
  "select",
  "select...",
  "please select",
]);

export function isPlaceholderOption(text: string, valueAttr?: string | null): boolean {
  const norm = normalizeChoiceText(text);
  if (!norm || PLACEHOLDER_OPTIONS.has(norm)) return true;
  if (valueAttr !== undefined && valueAttr !== null && valueAttr.trim() === "" && /^select/i.test(norm)) {
    return true;
  }
  return false;
}

export function isDisabledOption(el: Element): boolean {
  return (
    el.hasAttribute("disabled") ||
    el.getAttribute("aria-disabled") === "true" ||
    (el as HTMLOptionElement).disabled === true
  );
}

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
  if ((a === "male" && b.includes("female")) || (b === "male" && a.includes("female"))) {
    return false;
  }
  const shorter = a.length <= b.length ? a : b;
  const longer = a.length <= b.length ? b : a;
  const boundaryRe = new RegExp(`\\b${escapeRegExp(shorter)}\\b`, "i");
  if (boundaryRe.test(longer)) return true;
  return shorter.length >= 4 && longer.includes(shorter);
}

function expandChoiceSynonyms(norm: string): string[] {
  const out = [norm];
  if (/\b(b\.?\s*tech|b\.?\s*e\.?|b\.?\s*sc?\.?|b\.?\s*a\.?|bachelor(?:'s)?)\b/i.test(norm)) {
    out.push("bachelor", "bachelor's");
  }
  if (/\b(m\.?\s*tech|m\.?\s*e\.?|m\.?\s*sc?\.?|m\.?\s*a\.?|mba|master(?:'s)?)\b/i.test(norm)) {
    out.push("master", "master's");
  }
  if (/\b(ph\.?\s*d\.?|doctorate|doctoral)\b/i.test(norm)) {
    out.push("doctorate", "phd");
  }
  return out;
}

export function findMatchingOption<T extends Element>(
  candidates: T[],
  target: string,
  doc: Document
): T | undefined {
  const targetNorm = normalizeChoiceText(target);
  if (!targetNorm) return undefined;
  const enabled = candidates.filter((c) => !isDisabledOption(c));
  const exact = enabled.find((c) => optionText(c, doc) === targetNorm);
  if (exact) return exact;
  const directOverlap = enabled.find((c) => hasSafeTokenOverlap(optionText(c, doc), targetNorm));
  if (directOverlap) return directOverlap;
  for (const syn of expandChoiceSynonyms(targetNorm).slice(1)) {
    const synMatch = enabled.find((c) => hasSafeTokenOverlap(optionText(c, doc), syn));
    if (synMatch) return synMatch;
  }
  return undefined;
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
    "[role='option'], [role='menuitem'], li[data-value], lyte-drop-item, [class*='-option'], [data-automation-id='promptOption'], [data-automation-id='menuItem']";
  const controlledIds = [
    control.getAttribute("aria-controls"),
    control.getAttribute("aria-owns"),
  ]
    .filter((v): v is string => Boolean(v))
    .flatMap((v) => v.trim().split(/\s+/));

  const filterValid = (list: HTMLElement[]) =>
    list.filter((o) => {
      if (isDisabledOption(o)) return false;
      const txt = optionText(o, doc);
      return !isPlaceholderOption(txt, o.getAttribute("data-value"));
    });

  for (const cid of controlledIds) {
    const escaped = cid.replace(/["\\]/g, "\\$&");
    const container = deepQueryOne<HTMLElement>(doc, `[id="${escaped}"]`);
    if (container) {
      const scoped = filterValid(deepQueryAll<HTMLElement>(container, optSelector));
      if (scoped.length > 0) return scoped;
    }
  }

  return filterValid(deepQueryAll<HTMLElement>(doc, optSelector));
}

function verifyComboboxSelection(
  control: HTMLElement,
  matchedOption: HTMLElement,
  expectedValue: string,
  doc: Document
): boolean {
  if (matchedOption.getAttribute("aria-selected") === "true") return true;
  if (matchedOption.getAttribute("aria-checked") === "true") return true;
  if (matchedOption.getAttribute("aria-selected") === "false") return false;
  const expectedNorm = normalizeChoiceText(expectedValue);
  const optNorm = optionText(matchedOption, doc);

  if (control instanceof HTMLInputElement) {
    const valNorm = normalizeChoiceText(control.value);
    if (valNorm && (valNorm === expectedNorm || valNorm === optNorm || hasSafeTokenOverlap(valNorm, optNorm))) {
      return true;
    }
  }
  const valueText = normalizeChoiceText(
    control.getAttribute("aria-valuetext") ||
      control.querySelector("[class*='-singleValue'], .select__single-value")?.textContent ||
      control.textContent
  );
  if (valueText && (valueText === optNorm || hasSafeTokenOverlap(valueText, optNorm))) {
    return true;
  }
  // If the menu closed or option is no longer marked unselected while click was handled, accept
  if (control.getAttribute("aria-expanded") === "false" && matchedOption.getAttribute("aria-selected") !== "false") {
    return true;
  }
  // For simple static portals without aria-selected updates, trust click if not explicitly rejected
  return matchedOption.getAttribute("aria-selected") !== "false";
}

function findScrollableMenuContainer(doc: Document, control: HTMLElement, opts: HTMLElement[]): HTMLElement | null {
  const first = opts[0];
  if (first) {
    const parent = first.closest<HTMLElement>("[role='listbox'], .ReactVirtualized__Grid, [class*='-menu'], ul, [role='menu']");
    if (parent && parent.scrollHeight > parent.clientHeight) return parent;
  }
  const cid = control.getAttribute("aria-controls") || control.getAttribute("aria-owns");
  if (cid) {
    const el = deepQueryOne<HTMLElement>(doc, `[id="${cid.split(/\s+/)[0].replace(/["\\]/g, "\\$&")}"]`);
    if (el && el.scrollHeight > el.clientHeight) return el;
  }
  return null;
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
  ).filter((o) => !isDisabledOption(o) && !isPlaceholderOption(optionText(o, doc), o.getAttribute("data-value")));
  if (inlineOpts.length > 0) {
    const inlineMatch = findMatchingOption(inlineOpts, value, doc);
    if (inlineMatch) {
      clickElementSequence(inlineMatch);
      return "filled";
    }
  }

  const searchInput =
    control instanceof HTMLInputElement
      ? control
      : control.querySelector<HTMLInputElement>("input:not([type='hidden'])");
  const prevSearchValue = searchInput ? searchInput.value : "";

  const isWorkdayPrompt =
    Boolean(searchInput) &&
    (searchInput!.getAttribute("data-uxi-widget-type") === "selectinput" ||
      searchInput!.getAttribute("data-automation-id") === "searchBox" ||
      searchInput!.closest('[data-automation-id="multiSelectContainer"]') !== null);

  for (let attemptRound = 0; attemptRound < 2; attemptRound++) {
    // 2. Open trigger (avoid toggling closed if already expanded)
    const trigger =
      control.querySelector<HTMLElement>("[class*='-indicators'], button[aria-haspopup]") ||
      control;
    if (control.getAttribute("aria-expanded") !== "true") {
      clickElementSequence(trigger);
    }
    if (control.getAttribute("aria-expanded") === "false") {
      control.dispatchEvent(
        new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true, cancelable: true })
      );
    }

    // 3. Type search query if searchable combobox
    if (searchInput) {
      searchInput.focus();
      setNativeValueFn(searchInput, value);
      if (isWorkdayPrompt) {
        searchInput.dispatchEvent(
          new KeyboardEvent("keydown", {
            key: "Enter",
            code: "Enter",
            keyCode: 13,
            which: 13,
            bubbles: true,
            cancelable: true,
          })
        );
      }
    }

    // 4. Wait/poll briefly for portal or async options to render
    let portalOpts: HTMLElement[] = [];
    const maxPolls = isWorkdayPrompt ? 8 : 6;
    for (let poll = 0; poll < maxPolls; poll++) {
      portalOpts = collectScopedOptions(doc, control);
      if (portalOpts.length > 0) break;
      if (isWorkdayPrompt && poll === 1) {
        const searchBtn = searchInput
          ?.closest('[data-automation-id="multiSelectContainer"], [data-automation-id="multiselectInputContainer"]')
          ?.querySelector<HTMLElement>('[data-automation-id="promptSearchButton"]');
        if (searchBtn) clickElementSequence(searchBtn);
      }
      await new Promise((r) => setTimeout(r, isWorkdayPrompt ? 60 : 45));
    }

    let match = findMatchingOption(portalOpts, value, doc);
    if (!match && portalOpts.length > 0) {
      const scrollBox = findScrollableMenuContainer(doc, control, portalOpts);
      if (scrollBox) {
        for (let scrollRound = 0; scrollRound < 12; scrollRound++) {
          const prevTop = scrollBox.scrollTop;
          scrollBox.scrollTop = prevTop + Math.max(scrollBox.clientHeight * 0.75, 160);
          if (scrollBox.scrollTop === prevTop) break;
          await new Promise((r) => setTimeout(r, 25));
          portalOpts = collectScopedOptions(doc, control);
          match = findMatchingOption(portalOpts, value, doc);
          if (match) break;
        }
      }
    }
    if (!match) {
      // Do not leave unaccepted typed search text in a strict selection combobox
      if (searchInput && searchInput.value !== prevSearchValue) {
        setNativeValueFn(searchInput, prevSearchValue);
      }
      return "skipped";
    }

    clickElementSequence(match);
    await new Promise((r) => setTimeout(r, 25));

    if (verifyComboboxSelection(control, match, value, doc)) {
      control.dispatchEvent(new Event("blur", { bubbles: true }));
      return "filled";
    }

    // Retry fallback: keyboard ArrowDown + Enter on second attempt, or Escape before re-opening
    if (attemptRound === 1) {
      const idx = Math.max(0, portalOpts.indexOf(match));
      const target = searchInput || control;
      target.focus();
      for (let step = 0; step <= Math.min(idx, 10); step++) {
        target.dispatchEvent(
          new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true, cancelable: true })
        );
      }
      target.dispatchEvent(
        new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true })
      );
      await new Promise((r) => setTimeout(r, 25));
      if (verifyComboboxSelection(control, match, value, doc)) {
        control.dispatchEvent(new Event("blur", { bubbles: true }));
        return "filled";
      }
    } else {
      control.dispatchEvent(
        new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true })
      );
    }
  }

  return "failed";
}

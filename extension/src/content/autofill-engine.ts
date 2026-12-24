export interface ApprovedFieldMapping {
  field_id: string;
  value: string;
  skip?: boolean;
  replaceExisting?: boolean;
}

export interface AutofillReport {
  filled: string[];
  skipped: string[];
  failed: string[];
  needs_user_input: string[];
  resume_attachment: "USER_ACTION_REQUIRED" | "NOT_PRESENT";
  submission_performed: false;
}

function setNativeValue(
  el: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement,
  value: string
): void {
  const proto =
    el instanceof HTMLTextAreaElement
      ? HTMLTextAreaElement.prototype
      : el instanceof HTMLSelectElement
        ? HTMLSelectElement.prototype
        : HTMLInputElement.prototype;
  const descriptor = Object.getOwnPropertyDescriptor(proto, "value");
  if (descriptor?.set) {
    descriptor.set.call(el, value);
  } else {
    el.value = value;
  }
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
}

function findControl(doc: Document, fieldId: string): HTMLElement | null {
  const escaped = fieldId.replace(/["\\]/g, "\\$&");
  const byStamped = doc.querySelector<HTMLElement>(`[data-jobpilot-field-id="${escaped}"]`);
  if (byStamped) return byStamped;

  const byId = doc.getElementById(fieldId);
  if (byId) return byId;

  return doc.querySelector<HTMLElement>(`[name="${escaped}"]`);
}

function normalizeChoiceText(raw: string | null | undefined): string {
  return (raw || "").replace(/\s+/g, " ").replace(/[\s*:]+$/, "").trim().toLowerCase();
}

function optionText(el: Element, doc: Document): string {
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

function findMatchingElement<T extends Element>(
  candidates: T[],
  target: string,
  doc: Document
): T | undefined {
  const targetNorm = normalizeChoiceText(target);
  if (!targetNorm) return undefined;
  const exact = candidates.find((c) => optionText(c, doc) === targetNorm);
  if (exact) return exact;
  return candidates.find((c) => {
    const txt = optionText(c, doc);
    return txt && (txt.includes(targetNorm) || targetNorm.includes(txt));
  });
}

function fillNonNativeOrGroupControlSync(
  doc: Document,
  control: HTMLElement,
  value: string
): "filled" | "skipped" | "failed" | null {
  const role = control.getAttribute("role");

  // 1. ARIA radiogroup (Google Forms multiple choice, etc.)
  if (role === "radiogroup") {
    const radios = Array.from(control.querySelectorAll<HTMLElement>("[role='radio']"));
    const match = findMatchingElement(radios, value, doc);
    if (!match) return "failed";
    match.click();
    return "filled";
  }

  // 2. ARIA checkbox list (Google Forms checkboxes, etc.)
  if (role === "list" || (role === "group" && control.querySelector("[role='checkbox']"))) {
    const boxes = Array.from(control.querySelectorAll<HTMLElement>("[role='checkbox']"));
    const targets = value
      .split(/[,;\n]+/)
      .map((t) => normalizeChoiceText(t))
      .filter(Boolean);
    if (targets.length === 0) return "skipped";
    let matchedCount = 0;
    for (const box of boxes) {
      const boxTxt = optionText(box, doc);
      if (!boxTxt) continue;
      const shouldCheck = targets.some(
        (t) => boxTxt === t || boxTxt.includes(t) || t.includes(boxTxt)
      );
      if (shouldCheck) {
        matchedCount++;
        if (box.getAttribute("aria-checked") !== "true") {
          box.click();
        }
      }
    }
    return matchedCount > 0 ? "filled" : "failed";
  }

  // 3. ContentEditable rich-text input
  if (control.getAttribute("contenteditable") === "true") {
    control.focus();
    control.textContent = value;
    control.dispatchEvent(new Event("input", { bubbles: true }));
    control.dispatchEvent(new Event("change", { bubbles: true }));
    control.dispatchEvent(new Event("blur", { bubbles: true }));
    return "filled";
  }

  // 4. Custom dropdowns with inline options
  if (
    !(control instanceof HTMLInputElement) &&
    !(control instanceof HTMLTextAreaElement) &&
    !(control instanceof HTMLSelectElement)
  ) {
    const inlineOpts = Array.from(
      control.querySelectorAll<HTMLElement>("[role='option'], option, li, lyte-drop-item, [data-value]")
    );
    const match = findMatchingElement(inlineOpts, value, doc);
    if (!match) return null; // caller may try async portal open
    match.click();
    return "filled";
  }

  return null;
}

function fillNativeControl(
  doc: Document,
  control: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement,
  item: ApprovedFieldMapping
): "filled" | "skipped" | "failed" {
  if (control instanceof HTMLInputElement && control.type.toLowerCase() === "file") {
    return "skipped";
  }

  if (control instanceof HTMLInputElement && control.type.toLowerCase() === "radio") {
    const radios = control.name
      ? Array.from(
          doc.querySelectorAll<HTMLInputElement>(
            `input[type="radio"][name="${control.name.replace(/["\\]/g, "\\$&")}"]`
          )
        )
      : [control];
    const match = findMatchingElement(radios, item.value, doc) ||
      radios.find((r) => normalizeChoiceText(r.value) === normalizeChoiceText(item.value));
    if (!match) return "failed";
    match.checked = true;
    match.click();
    match.dispatchEvent(new Event("change", { bubbles: true }));
    return match.checked ? "filled" : "failed";
  }

  if (control instanceof HTMLInputElement && control.type.toLowerCase() === "checkbox") {
    const namedBoxes = control.name
      ? Array.from(
          doc.querySelectorAll<HTMLInputElement>(
            `input[type="checkbox"][name="${control.name.replace(/["\\]/g, "\\$&")}"]`
          )
        )
      : [control];
    if (namedBoxes.length > 1) {
      const targets = item.value
        .split(/[,;\n]+/)
        .map((t) => normalizeChoiceText(t))
        .filter(Boolean);
      let matched = 0;
      for (const cb of namedBoxes) {
        const cbTxt = optionText(cb, doc) || normalizeChoiceText(cb.value);
        if (targets.some((t) => cbTxt === t || cbTxt.includes(t) || t.includes(cbTxt))) {
          matched++;
          if (!cb.checked) {
            cb.checked = true;
            cb.dispatchEvent(new Event("change", { bubbles: true }));
          }
        }
      }
      return matched > 0 ? "filled" : "failed";
    }
    const targetChecked = ["true", "yes", "1", "on"].includes(item.value.toLowerCase());
    control.checked = targetChecked;
    control.dispatchEvent(new Event("change", { bubbles: true }));
    return control.checked === targetChecked ? "filled" : "failed";
  }

  // Preserve existing non-empty form values unless user explicitly approves replacement
  if (
    (control instanceof HTMLInputElement || control instanceof HTMLTextAreaElement) &&
    control.value.trim() &&
    !item.replaceExisting
  ) {
    return "skipped";
  }

  if (control instanceof HTMLSelectElement) {
    const targetLower = normalizeChoiceText(item.value);
    const opts = Array.from(control.options);
    const matchOption =
      opts.find(
        (o) =>
          normalizeChoiceText(o.value) === targetLower ||
          normalizeChoiceText(o.text) === targetLower
      ) ||
      opts.find((o) => {
        const txt = normalizeChoiceText(o.text);
        return txt && (txt.includes(targetLower) || targetLower.includes(txt));
      });
    if (!matchOption) return "failed";
    setNativeValue(control, matchOption.value);
    return control.value === matchOption.value ? "filled" : "failed";
  }

  setNativeValue(control, item.value);
  return control.value === item.value ? "filled" : "failed";
}

export function performAutofill(
  doc: Document,
  mappings: ApprovedFieldMapping[],
  needsUserInputIds: string[] = []
): AutofillReport {
  const filled: string[] = [];
  const skipped: string[] = [];
  const failed: string[] = [];
  const hasFileInput = doc.querySelector('input[type="file"]') !== null;

  for (const item of mappings) {
    if (item.skip || !item.value) {
      skipped.push(item.field_id);
      continue;
    }

    const control = findControl(doc, item.field_id);
    if (!control || (control as HTMLInputElement).disabled) {
      failed.push(item.field_id);
      continue;
    }

    const nonNative = fillNonNativeOrGroupControlSync(doc, control, item.value);
    if (nonNative !== null) {
      if (nonNative === "filled") filled.push(item.field_id);
      else if (nonNative === "skipped") skipped.push(item.field_id);
      else failed.push(item.field_id);
      continue;
    }

    if (
      !(control instanceof HTMLInputElement) &&
      !(control instanceof HTMLTextAreaElement) &&
      !(control instanceof HTMLSelectElement)
    ) {
      skipped.push(item.field_id);
      continue;
    }

    const nativeRes = fillNativeControl(doc, control, item);
    if (nativeRes === "filled") filled.push(item.field_id);
    else if (nativeRes === "skipped") skipped.push(item.field_id);
    else failed.push(item.field_id);
  }

  return {
    filled,
    skipped,
    failed,
    needs_user_input: needsUserInputIds,
    resume_attachment: hasFileInput ? "USER_ACTION_REQUIRED" : "NOT_PRESENT",
    submission_performed: false,
  };
}

export async function performAutofillAsync(
  doc: Document,
  mappings: ApprovedFieldMapping[],
  needsUserInputIds: string[] = []
): Promise<AutofillReport> {
  const filled: string[] = [];
  const skipped: string[] = [];
  const failed: string[] = [];
  const hasFileInput = doc.querySelector('input[type="file"]') !== null;

  for (const item of mappings) {
    if (item.skip || !item.value) {
      skipped.push(item.field_id);
      continue;
    }

    const control = findControl(doc, item.field_id);
    if (!control || (control as HTMLInputElement).disabled) {
      failed.push(item.field_id);
      continue;
    }

    const nonNative = fillNonNativeOrGroupControlSync(doc, control, item.value);
    if (nonNative !== null) {
      if (nonNative === "filled") filled.push(item.field_id);
      else if (nonNative === "skipped") skipped.push(item.field_id);
      else failed.push(item.field_id);
      continue;
    }

    // Portal custom dropdowns (Google Forms [role="listbox"], MUI, Radix, React-Select)
    if (
      !(control instanceof HTMLInputElement) &&
      !(control instanceof HTMLTextAreaElement) &&
      !(control instanceof HTMLSelectElement)
    ) {
      control.click();
      await new Promise((r) => setTimeout(r, 80));
      const portalOpts = Array.from(
        doc.querySelectorAll<HTMLElement>(
          "[role='option'], [role='menuitem'], li[data-value], lyte-drop-item"
        )
      ).filter((o) => {
        const txt = optionText(o, doc);
        return Boolean(txt) && txt !== "choose";
      });
      const match = findMatchingElement(portalOpts, item.value, doc);
      if (match) {
        match.click();
        filled.push(item.field_id);
      } else {
        skipped.push(item.field_id);
      }
      continue;
    }

    const nativeRes = fillNativeControl(doc, control, item);
    if (nativeRes === "filled") filled.push(item.field_id);
    else if (nativeRes === "skipped") skipped.push(item.field_id);
    else failed.push(item.field_id);
  }

  return {
    filled,
    skipped,
    failed,
    needs_user_input: needsUserInputIds,
    resume_attachment: hasFileInput ? "USER_ACTION_REQUIRED" : "NOT_PRESENT",
    submission_performed: false,
  };
}

import {
  fillCustomComboboxOrDropdown,
  findMatchingOption,
  isPlaceholderOption,
  normalizeChoiceText,
  optionText,
} from "./combobox-filler";
import { attachFileToControl, type FileAttachmentPayload } from "./file-filler";
import { deepQueryOne, detectFormFields } from "./form-detector";
import type { DetectedField } from "../shared/schemas";
import {
  executeUndo,
  saveUndoSnapshot,
  type FillSnapshotEntry,
  type UndoReport,
} from "./undo-manager";

export interface ApprovedFieldMapping {
  field_id: string;
  value: string;
  skip?: boolean;
  replaceExisting?: boolean;
  fileAttachment?: FileAttachmentPayload;
}

export interface AutofillReport {
  filled: string[];
  skipped: string[];
  failed: string[];
  needs_user_input: string[];
  resume_attachment: "ATTACHED" | "USER_ACTION_REQUIRED" | "NOT_PRESENT";
  submission_performed: false;
  newly_revealed_fields?: DetectedField[];
}

export function formatDateForInput(el: HTMLInputElement, rawValue: string): string {
  const trimmed = rawValue.trim();
  if (!trimmed) return rawValue;
  const inputType = (el.type || "").toLowerCase();
  const ph = (el.getAttribute("placeholder") || "").toUpperCase();
  if (inputType !== "date" && !/(MM\/DD\/YYYY|DD\/MM\/YYYY|YYYY-MM-DD|MM\/YYYY)/.test(ph)) {
    return rawValue;
  }

  let year = "";
  let month = "01";
  let day = "01";

  const isoMatch = /^(\d{4})-(\d{1,2})(?:-(\d{1,2}))?$/.exec(trimmed);
  const slashMatch = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(trimmed);
  const ymSlashMatch = /^(\d{1,2})\/(\d{4})$/.exec(trimmed);
  const yearOnly = /^(\d{4})$/.exec(trimmed);

  if (isoMatch) {
    year = isoMatch[1];
    month = isoMatch[2].padStart(2, "0");
    day = (isoMatch[3] || "01").padStart(2, "0");
  } else if (slashMatch) {
    const a = Number(slashMatch[1]);
    const b = Number(slashMatch[2]);
    year = slashMatch[3];
    if (a > 12) {
      day = String(a).padStart(2, "0");
      month = String(b).padStart(2, "0");
    } else {
      month = String(a).padStart(2, "0");
      day = String(b).padStart(2, "0");
    }
  } else if (ymSlashMatch) {
    month = ymSlashMatch[1].padStart(2, "0");
    year = ymSlashMatch[2];
  } else if (yearOnly) {
    year = yearOnly[1];
  } else {
    return rawValue;
  }

  if (inputType === "date" || ph.includes("YYYY-MM-DD")) {
    return `${year}-${month}-${day}`;
  }
  if (ph.includes("DD/MM/YYYY")) {
    return `${day}/${month}/${year}`;
  }
  if (ph.includes("MM/DD/YYYY")) {
    return `${month}/${day}/${year}`;
  }
  if (ph.includes("MM/YYYY")) {
    return `${month}/${year}`;
  }
  return rawValue;
}

function resetReactValueTracker(el: Element, prevValue: string): void {
  const tracker = (el as { _valueTracker?: { setValue?: (v: string) => void } })._valueTracker;
  if (tracker && typeof tracker.setValue === "function") {
    tracker.setValue(prevValue);
  }
}

function dispatchInputEvent(el: HTMLElement, value: string): void {
  try {
    el.dispatchEvent(
      new InputEvent("input", {
        bubbles: true,
        cancelable: true,
        composed: true,
        inputType: "insertReplacementText",
        data: value,
      })
    );
  } catch {
    el.dispatchEvent(new Event("input", { bubbles: true, cancelable: true }));
  }
}

function setNativeValue(
  el: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement,
  value: string
): void {
  const prev = el.value;
  el.focus();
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
  resetReactValueTracker(el, prev);
  dispatchInputEvent(el, value);
  el.dispatchEvent(new Event("change", { bubbles: true, cancelable: true }));
  el.dispatchEvent(new Event("blur", { bubbles: true }));
}

function setNativeChecked(el: HTMLInputElement, checked: boolean): void {
  const prev = el.checked;
  const descriptor = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "checked");
  if (descriptor?.set) {
    descriptor.set.call(el, checked);
  } else {
    el.checked = checked;
  }
  resetReactValueTracker(el, String(prev));
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
}

function isVisuallyHidden(el: HTMLElement): boolean {
  const style = el.ownerDocument.defaultView?.getComputedStyle(el);
  if (!style) return false;
  return style.display === "none" || style.opacity === "0" || style.visibility === "hidden";
}

function clickVisualProxy(doc: Document, el: HTMLInputElement): void {
  const id = el.getAttribute("id");
  if (id) {
    const lbl = doc.querySelector<HTMLElement>(`label[for="${id.replace(/["\\]/g, "\\$&")}"]`);
    if (lbl) {
      lbl.click();
      return;
    }
  }
  const wrap = el.closest("label");
  if (wrap) {
    wrap.click();
    return;
  }
  const proxy = el.parentElement?.querySelector<HTMLElement>(".jqradio, .iCheck-helper");
  if (proxy) proxy.click();
}

function findControl(doc: Document, fieldId: string): HTMLElement | null {
  const escaped = fieldId.replace(/["\\]/g, "\\$&");
  const byStamped = deepQueryOne<HTMLElement>(doc, `[data-jobpilot-field-id="${escaped}"]`);
  if (byStamped) return byStamped;

  const byId = doc.getElementById(fieldId);
  if (byId) return byId;

  return deepQueryOne<HTMLElement>(doc, `[name="${escaped}"]`);
}

function captureSnapshot(fieldId: string, control: HTMLElement): FillSnapshotEntry | null {
  if (control.getAttribute("contenteditable") === "true") {
    return {
      fieldId,
      kind: "contenteditable",
      previousValue: control.textContent || "",
    };
  }
  if (control instanceof HTMLInputElement) {
    const t = control.type.toLowerCase();
    if (t === "file") return null;
    if (t === "checkbox" || t === "radio") {
      return {
        fieldId,
        kind: "checked",
        previousValue: control.value,
        previousChecked: control.checked,
      };
    }
    return { fieldId, kind: "value", previousValue: control.value };
  }
  if (control instanceof HTMLTextAreaElement || control instanceof HTMLSelectElement) {
    return { fieldId, kind: "value", previousValue: control.value };
  }
  return null;
}

function fillNonNativeOrGroupControlSync(
  doc: Document,
  control: HTMLElement,
  value: string
): "filled" | "skipped" | "failed" | null {
  const role = control.getAttribute("role");

  if (role === "radiogroup") {
    const radios = Array.from(control.querySelectorAll<HTMLElement>("[role='radio']"));
    const match = findMatchingOption(radios, value, doc);
    if (!match) return "failed";
    match.click();
    if (match.hasAttribute("aria-checked") && match.getAttribute("aria-checked") !== "true") {
      match.click();
    }
    return "filled";
  }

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
        (t) => boxTxt === t || (t.length >= 4 && boxTxt.includes(t)) || (boxTxt.length >= 4 && t.includes(boxTxt))
      );
      if (shouldCheck) {
        if (box.getAttribute("aria-checked") !== "true") {
          box.click();
          if (box.hasAttribute("aria-checked") && box.getAttribute("aria-checked") !== "true") {
            box.click();
          }
        }
        if (!box.hasAttribute("aria-checked") || box.getAttribute("aria-checked") === "true") {
          matchedCount++;
        }
      }
    }
    return matchedCount > 0 ? "filled" : "failed";
  }

  if (control.getAttribute("contenteditable") === "true") {
    control.focus();
    control.textContent = value;
    dispatchInputEvent(control, value);
    control.dispatchEvent(new Event("change", { bubbles: true }));
    control.dispatchEvent(new Event("blur", { bubbles: true }));
    return "filled";
  }

  if (
    !(control instanceof HTMLInputElement) &&
    !(control instanceof HTMLTextAreaElement) &&
    !(control instanceof HTMLSelectElement)
  ) {
    const inlineOpts = Array.from(
      control.querySelectorAll<HTMLElement>("[role='option'], option, li, lyte-drop-item, [data-value]")
    );
    const match = findMatchingOption(inlineOpts, value, doc);
    if (!match) return null;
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
    if (item.fileAttachment) {
      return attachFileToControl(control, item.fileAttachment) ? "filled" : "failed";
    }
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
    const match =
      findMatchingOption(radios, item.value, doc) ||
      radios.find((r) => normalizeChoiceText(r.value) === normalizeChoiceText(item.value));
    if (!match) return "failed";
    if (isVisuallyHidden(match)) {
      clickVisualProxy(doc, match);
    }
    setNativeChecked(match, true);
    match.click();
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
        if (
          targets.some(
            (t) =>
              cbTxt === t ||
              (t.length >= 4 && cbTxt.includes(t)) ||
              (cbTxt.length >= 4 && t.includes(cbTxt))
          )
        ) {
          matched++;
          if (!cb.checked) {
            if (isVisuallyHidden(cb)) clickVisualProxy(doc, cb);
            setNativeChecked(cb, true);
          }
        }
      }
      return matched > 0 ? "filled" : "failed";
    }
    const targetChecked = ["true", "yes", "1", "on"].includes(item.value.toLowerCase());
    if (isVisuallyHidden(control) && control.checked !== targetChecked) {
      clickVisualProxy(doc, control);
    }
    setNativeChecked(control, targetChecked);
    return control.checked === targetChecked ? "filled" : "failed";
  }

  if (
    (control instanceof HTMLInputElement || control instanceof HTMLTextAreaElement) &&
    control.value.trim() &&
    !item.replaceExisting
  ) {
    return "skipped";
  }

  if (control instanceof HTMLSelectElement) {
    const targetLower = normalizeChoiceText(item.value);
    const opts = Array.from(control.options).filter(
      (o) => !o.disabled && !isPlaceholderOption(o.text, o.value)
    );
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
    if (control.value !== matchOption.value) {
      matchOption.selected = true;
      setNativeValue(control, matchOption.value);
    }
    return control.value === matchOption.value ? "filled" : "failed";
  }

  const targetValue =
    control instanceof HTMLInputElement ? formatDateForInput(control, item.value) : item.value;
  setNativeValue(control, targetValue);
  if (control.value !== targetValue && typeof doc.execCommand === "function") {
    try {
      control.focus();
      doc.execCommand("selectAll", false);
      doc.execCommand("insertText", false, targetValue);
    } catch {
      // ignore execCommand failures
    }
  }
  return control.value === targetValue ? "filled" : "failed";
}

export function performAutofill(
  doc: Document,
  mappings: ApprovedFieldMapping[],
  needsUserInputIds: string[] = []
): AutofillReport {
  const filled: string[] = [];
  const skipped: string[] = [];
  const failed: string[] = [];
  const snapshotEntries: FillSnapshotEntry[] = [];
  const hasFileInput = deepQueryOne(doc, 'input[type="file"]') !== null;
  let attachedAnyFile = false;

  for (const item of mappings) {
    if (item.skip || (!item.value && !item.fileAttachment)) {
      skipped.push(item.field_id);
      continue;
    }

    const control = findControl(doc, item.field_id);
    if (!control || (control as HTMLInputElement).disabled) {
      failed.push(item.field_id);
      continue;
    }

    const snap = captureSnapshot(item.field_id, control);
    const nonNative = fillNonNativeOrGroupControlSync(doc, control, item.value);
    if (nonNative !== null) {
      if (nonNative === "filled") {
        filled.push(item.field_id);
        if (snap) snapshotEntries.push(snap);
      } else if (nonNative === "skipped") skipped.push(item.field_id);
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
    if (nativeRes === "filled") {
      filled.push(item.field_id);
      if (item.fileAttachment) attachedAnyFile = true;
      if (snap) snapshotEntries.push(snap);
    } else if (nativeRes === "skipped") skipped.push(item.field_id);
    else failed.push(item.field_id);
  }

  if (snapshotEntries.length > 0) saveUndoSnapshot(snapshotEntries);

  return {
    filled,
    skipped,
    failed,
    needs_user_input: needsUserInputIds,
    resume_attachment: attachedAnyFile
      ? "ATTACHED"
      : hasFileInput
        ? "USER_ACTION_REQUIRED"
        : "NOT_PRESENT",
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
  const snapshotEntries: FillSnapshotEntry[] = [];
  const hasFileInput = deepQueryOne(doc, 'input[type="file"]') !== null;
  let attachedAnyFile = false;

  for (const item of mappings) {
    if (item.skip || (!item.value && !item.fileAttachment)) {
      skipped.push(item.field_id);
      continue;
    }

    const control = findControl(doc, item.field_id);
    if (!control || (control as HTMLInputElement).disabled) {
      failed.push(item.field_id);
      continue;
    }

    const snap = captureSnapshot(item.field_id, control);
    const nonNative = fillNonNativeOrGroupControlSync(doc, control, item.value);
    if (nonNative !== null) {
      if (nonNative === "filled") {
        filled.push(item.field_id);
        if (snap) snapshotEntries.push(snap);
      } else if (nonNative === "skipped") skipped.push(item.field_id);
      else failed.push(item.field_id);
      continue;
    }

    const isSearchableComboboxInput =
      control instanceof HTMLInputElement &&
      (control.getAttribute("role") === "combobox" ||
        control.getAttribute("aria-autocomplete") === "list" ||
        control.getAttribute("aria-autocomplete") === "both" ||
        control.getAttribute("data-uxi-widget-type") === "selectinput" ||
        control.getAttribute("data-automation-id") === "searchBox" ||
        control.closest('[data-automation-id="multiSelectContainer"]') !== null);

    if (
      isSearchableComboboxInput ||
      (!(control instanceof HTMLInputElement) &&
        !(control instanceof HTMLTextAreaElement) &&
        !(control instanceof HTMLSelectElement))
    ) {
      const comboRes = await fillCustomComboboxOrDropdown(doc, control, item.value, setNativeValue);
      if (comboRes === "filled") {
        filled.push(item.field_id);
        if (snap) snapshotEntries.push(snap);
      } else if (comboRes === "skipped") skipped.push(item.field_id);
      else failed.push(item.field_id);
      continue;
    }

    const nativeRes = fillNativeControl(doc, control, item);
    if (nativeRes === "filled") {
      filled.push(item.field_id);
      if (item.fileAttachment) attachedAnyFile = true;
      if (snap) snapshotEntries.push(snap);
    } else if (nativeRes === "skipped") skipped.push(item.field_id);
    else failed.push(item.field_id);
  }

  if (snapshotEntries.length > 0) saveUndoSnapshot(snapshotEntries);

  let newlyRevealed: DetectedField[] | undefined;
  if (filled.length > 0) {
    await new Promise((r) => setTimeout(r, 120));
    const knownIds = new Set<string>([
      ...mappings.map((m) => m.field_id),
      ...needsUserInputIds,
    ]);
    const currentFields = detectFormFields(doc, doc.location?.href || "");
    const added = currentFields.filter((f) => !knownIds.has(f.field_id));
    if (added.length > 0) {
      newlyRevealed = added;
    }
  }

  return {
    filled,
    skipped,
    failed,
    needs_user_input: needsUserInputIds,
    resume_attachment: attachedAnyFile
      ? "ATTACHED"
      : hasFileInput
        ? "USER_ACTION_REQUIRED"
        : "NOT_PRESENT",
    submission_performed: false,
    ...(newlyRevealed ? { newly_revealed_fields: newlyRevealed } : {}),
  };
}

export function undoLastAutofill(doc: Document): UndoReport {
  return executeUndo(doc, findControl, setNativeValue, setNativeChecked);
}

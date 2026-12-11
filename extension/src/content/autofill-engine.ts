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

function findControl(
  doc: Document,
  fieldId: string
): HTMLElement | null {
  const escaped = fieldId.replace(/["\\]/g, "\\$&");
  const byStamped = doc.querySelector<HTMLElement>(`[data-jobpilot-field-id="${escaped}"]`);
  if (byStamped) return byStamped;

  const byId = doc.getElementById(fieldId);
  if (byId) return byId;

  return doc.querySelector<HTMLElement>(`[name="${escaped}"]`);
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

    // Handle custom dropdowns separately without selecting arbitrary options
    if (
      !(control instanceof HTMLInputElement) &&
      !(control instanceof HTMLTextAreaElement) &&
      !(control instanceof HTMLSelectElement)
    ) {
      const targetLower = item.value.toLowerCase();
      const optionEl = Array.from(
        control.querySelectorAll<HTMLElement>("[role='option'], option, li, lyte-drop-item")
      ).find((o) => (o.textContent?.trim() || "").toLowerCase() === targetLower);
      if (!optionEl) {
        skipped.push(item.field_id);
        continue;
      }
      optionEl.click();
      filled.push(item.field_id);
      continue;
    }

    if (control instanceof HTMLInputElement && control.type.toLowerCase() === "file") {
      // Browser security forbids silent file attachment
      skipped.push(item.field_id);
      continue;
    }

    // Preserve existing non-empty form values unless user explicitly approves replacement
    if (
      (control instanceof HTMLInputElement || control instanceof HTMLTextAreaElement) &&
      control.type.toLowerCase() !== "checkbox" &&
      control.value.trim() &&
      !item.replaceExisting
    ) {
      skipped.push(item.field_id);
      continue;
    }

    if (control instanceof HTMLInputElement && control.type.toLowerCase() === "checkbox") {
      const targetChecked = ["true", "yes", "1", "on"].includes(item.value.toLowerCase());
      control.checked = targetChecked;
      control.dispatchEvent(new Event("change", { bubbles: true }));
      if (control.checked === targetChecked) {
        filled.push(item.field_id);
      } else {
        failed.push(item.field_id);
      }
      continue;
    }

    if (control instanceof HTMLSelectElement) {
      const targetLower = item.value.toLowerCase();
      const matchOption = Array.from(control.options).find(
        (o) => o.value.toLowerCase() === targetLower || o.text.trim().toLowerCase() === targetLower
      );
      if (!matchOption) {
        failed.push(item.field_id);
        continue;
      }
      setNativeValue(control, matchOption.value);
      if (control.value === matchOption.value) {
        filled.push(item.field_id);
      } else {
        failed.push(item.field_id);
      }
      continue;
    }

    setNativeValue(control, item.value);
    if (control.value === item.value) {
      filled.push(item.field_id);
    } else {
      failed.push(item.field_id);
    }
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

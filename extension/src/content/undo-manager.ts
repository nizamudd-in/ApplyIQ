export interface FillSnapshotEntry {
  fieldId: string;
  kind: "value" | "checked" | "contenteditable";
  previousValue: string;
  previousChecked?: boolean;
}

export interface UndoReport {
  restored: string[];
  failed: string[];
}

let lastSnapshot: FillSnapshotEntry[] = [];

export function saveUndoSnapshot(entries: FillSnapshotEntry[]): void {
  lastSnapshot = entries.slice();
}

export function hasUndoSnapshot(): boolean {
  return lastSnapshot.length > 0;
}

export function clearUndoSnapshot(): void {
  lastSnapshot = [];
}

export function executeUndo(
  doc: Document,
  findControlFn: (doc: Document, fieldId: string) => HTMLElement | null,
  setNativeValueFn: (
    el: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement,
    val: string
  ) => void,
  setNativeCheckedFn: (el: HTMLInputElement, checked: boolean) => void
): UndoReport {
  const restored: string[] = [];
  const failed: string[] = [];
  const entries = lastSnapshot.slice().reverse();
  lastSnapshot = [];

  for (const entry of entries) {
    const control = findControlFn(doc, entry.fieldId);
    if (!control) {
      failed.push(entry.fieldId);
      continue;
    }
    try {
      if (entry.kind === "contenteditable") {
        control.textContent = entry.previousValue;
        control.dispatchEvent(new Event("input", { bubbles: true }));
        control.dispatchEvent(new Event("change", { bubbles: true }));
        restored.push(entry.fieldId);
      } else if (entry.kind === "checked" && control instanceof HTMLInputElement) {
        setNativeCheckedFn(control, Boolean(entry.previousChecked));
        restored.push(entry.fieldId);
      } else if (
        control instanceof HTMLInputElement ||
        control instanceof HTMLTextAreaElement ||
        control instanceof HTMLSelectElement
      ) {
        setNativeValueFn(control, entry.previousValue);
        restored.push(entry.fieldId);
      } else {
        failed.push(entry.fieldId);
      }
    } catch {
      failed.push(entry.fieldId);
    }
  }

  return { restored, failed };
}

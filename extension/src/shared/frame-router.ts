import type { ApprovedFieldMapping, AutofillReport } from "../content/autofill-engine";
import type { UndoReport } from "../content/undo-manager";
import type { DetectedField } from "./schemas";

const FRAME_PREFIX_RE = /^f(\d+)::([\s\S]+)$/;

export function encodeFrameFieldId(frameId: number, rawFieldId: string): string {
  if (!frameId || frameId === 0) return rawFieldId;
  return `f${frameId}::${rawFieldId}`;
}

export function decodeFrameFieldId(fieldId: string): { frameId: number; rawFieldId: string } {
  const m = FRAME_PREFIX_RE.exec(fieldId);
  if (!m) return { frameId: 0, rawFieldId: fieldId };
  return { frameId: Number(m[1]), rawFieldId: m[2] };
}

export function groupMappingsByFrame(
  mappings: ApprovedFieldMapping[]
): Map<number, ApprovedFieldMapping[]> {
  const byFrame = new Map<number, ApprovedFieldMapping[]>();
  for (const item of mappings) {
    const { frameId, rawFieldId } = decodeFrameFieldId(item.field_id);
    const list = byFrame.get(frameId) ?? [];
    list.push({ ...item, field_id: rawFieldId });
    byFrame.set(frameId, list);
  }
  return byFrame;
}

export function mergeAutofillReports(
  frameReports: Array<{ frameId: number; report: AutofillReport }>,
  needsUserInputIds: string[]
): AutofillReport {
  const filled: string[] = [];
  const skipped: string[] = [];
  const failed: string[] = [];
  const newlyRevealed: DetectedField[] = [];
  let resumeAttachment: AutofillReport["resume_attachment"] = "NOT_PRESENT";

  for (const { frameId, report } of frameReports) {
    for (const id of report.filled) filled.push(encodeFrameFieldId(frameId, id));
    for (const id of report.skipped) skipped.push(encodeFrameFieldId(frameId, id));
    for (const id of report.failed) failed.push(encodeFrameFieldId(frameId, id));
    for (const f of report.newly_revealed_fields ?? []) {
      newlyRevealed.push({ ...f, field_id: encodeFrameFieldId(frameId, f.field_id) });
    }
    if (report.resume_attachment === "ATTACHED") {
      resumeAttachment = "ATTACHED";
    } else if (
      report.resume_attachment === "USER_ACTION_REQUIRED" &&
      resumeAttachment !== "ATTACHED"
    ) {
      resumeAttachment = "USER_ACTION_REQUIRED";
    }
  }

  return {
    filled,
    skipped,
    failed,
    needs_user_input: needsUserInputIds,
    resume_attachment: resumeAttachment,
    submission_performed: false,
    ...(newlyRevealed.length > 0 ? { newly_revealed_fields: newlyRevealed } : {}),
  };
}

export function mergeUndoReports(
  frameReports: Array<{ frameId: number; report: UndoReport }>
): UndoReport {
  const restored: string[] = [];
  const failed: string[] = [];
  for (const { frameId, report } of frameReports) {
    for (const id of report.restored) restored.push(encodeFrameFieldId(frameId, id));
    for (const id of report.failed) failed.push(encodeFrameFieldId(frameId, id));
  }
  return { restored, failed };
}

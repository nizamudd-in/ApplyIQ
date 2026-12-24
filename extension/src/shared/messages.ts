import type { ApprovedFieldMapping, AutofillReport } from "../content/autofill-engine";
import type { UndoReport } from "../content/undo-manager";
import type { PageExtractionResult } from "./schemas";

export type ExtensionMessage =
  | { type: "EXTRACT_PAGE" }
  | { type: "PAGE_EXTRACTED"; payload: PageExtractionResult }
  | {
    type: "PERFORM_AUTOFILL";
    payload: { mappings: ApprovedFieldMapping[]; needsUserInputIds: string[] };
  }
  | { type: "AUTOFILL_DONE"; payload: AutofillReport }
  | { type: "UNDO_AUTOFILL" }
  | { type: "UNDO_DONE"; payload: UndoReport }
  | { type: "GET_SESSION" }
  | { type: "SIGN_IN"; payload: { apiBaseUrl: string; email: string; password: string } }
  | { type: "SIGN_OUT" }
  | {
    type: "PREPARE_APPLICATION";
    payload: {
      extraction: PageExtractionResult;
      idempotencyKey: string;
      tabId?: number;
      contextId?: string | null;
      includeCoverLetter?: boolean;
    };
  }
  | { type: "SAVE_CONTEXT"; payload: { extraction: PageExtractionResult; tabId?: number } }
  | { type: "AUTO_SAVE_JD_CONTEXT"; payload: { extraction: PageExtractionResult } }
  | {
    type: "RESOLVE_CONTEXT";
    payload: { url: string; tabId?: number; jobTitle?: string; company?: string };
  }
  | { type: "GET_PREPARATION"; payload: { preparationId: string } }
  | { type: "CANCEL_PREPARATION"; payload: { preparationId: string } }
  | {
    type: "DOWNLOAD_RESUME";
    payload: { tailoredResumeId: string; version: number; format?: "pdf" | "docx" };
  }
  | {
    type: "DOWNLOAD_COVER_LETTER";
    payload: { preparationId: string };
  }
  | {
    type: "REPORT_AUTOFILL";
    payload: { preparationId: string; report: AutofillReport };
  };

export function isExtensionMessage(msg: unknown): msg is ExtensionMessage {
  if (typeof msg !== "object" || msg === null) return false;
  const m = msg as { type?: unknown };
  return typeof m.type === "string";
}

import type { StorageAreaLike } from "./panel-state";

export const FIELD_MEMORY_KEY = "jobpilot_field_signature_memory";
const MAX_MEMORY_ENTRIES = 200;

export interface FieldMemoryEntry {
  value: string;
  updatedAt: number;
}

export type FieldMemoryMap = Record<string, FieldMemoryEntry>;

function defaultStorage(): StorageAreaLike | null {
  if (typeof chrome !== "undefined" && chrome.storage?.local) {
    return chrome.storage.local;
  }
  return null;
}

export function computeFieldSignature(meta: {
  label?: string;
  placeholder?: string;
  control_type?: string;
}): string {
  const lbl = (meta.label || "").replace(/\s+/g, " ").replace(/[\s*:]+$/, "").trim().toLowerCase();
  if (!lbl) return "";
  const ph = (meta.placeholder || "").replace(/\s+/g, " ").trim().toLowerCase();
  const ctrl = (meta.control_type || "").replace(/\s+/g, " ").trim().toLowerCase();
  return `${lbl}|${ph}|${ctrl}`;
}

export async function loadFieldMemory(
  storage: StorageAreaLike | null = defaultStorage()
): Promise<FieldMemoryMap> {
  if (!storage) return {};
  try {
    const res = await storage.get(FIELD_MEMORY_KEY);
    const raw = res[FIELD_MEMORY_KEY];
    return raw && typeof raw === "object" ? (raw as FieldMemoryMap) : {};
  } catch {
    return {};
  }
}

export async function saveFieldMemoryEntry(
  signature: string,
  value: string,
  storage: StorageAreaLike | null = defaultStorage()
): Promise<FieldMemoryMap> {
  if (!signature || !value.trim() || !storage) return {};
  const current = await loadFieldMemory(storage);
  const next: FieldMemoryMap = {
    ...current,
    [signature]: { value: value.trim(), updatedAt: Date.now() },
  };
  const keys = Object.keys(next);
  if (keys.length > MAX_MEMORY_ENTRIES) {
    keys.sort((a, b) => next[b].updatedAt - next[a].updatedAt);
    for (const k of keys.slice(MAX_MEMORY_ENTRIES)) {
      delete next[k];
    }
  }
  await storage.set({ [FIELD_MEMORY_KEY]: next });
  return next;
}

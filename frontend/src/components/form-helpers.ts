import { ApiError } from "@/lib/api";

/** Map an API error into { field: message } plus a general message for display. */
export function apiErrors(e: unknown): { general: string; fields: Record<string, string> } {
  if (e instanceof ApiError) {
    const fields = e.fieldErrors();
    const general = Object.keys(fields).length ? `${e.message}: ${Object.entries(fields).map(([k, v]) => `${k.split(".").pop()} — ${v}`).join("; ")}` : e.message;
    return { general, fields };
  }
  return { general: e instanceof Error ? e.message : "Unexpected error", fields: {} };
}

export const blankToNull = <T extends Record<string, unknown>>(o: T): T =>
  Object.fromEntries(Object.entries(o).map(([k, v]) => [k, typeof v === "string" && v.trim() === "" ? null : v])) as T;

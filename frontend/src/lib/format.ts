/** Display helpers. Money arrives from the API as exact decimal strings; we only format, never compute totals client-side. */

export function money(amount: string | number | null | undefined, currency?: string | null): string {
  if (amount === null || amount === undefined || amount === "") return "—";
  const n = typeof amount === "number" ? amount : Number(amount);
  if (!Number.isFinite(n)) return String(amount);
  try {
    return new Intl.NumberFormat("en-IN", currency ? { style: "currency", currency, maximumFractionDigits: 2 } : { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(n);
  } catch {
    return `${currency ?? ""} ${n.toFixed(2)}`.trim();
  }
}

export function moneyMap(m: Record<string, string> | null | undefined): string {
  if (!m || Object.keys(m).length === 0) return "—";
  return Object.entries(m)
    .map(([c, v]) => money(v, c))
    .join(" · ");
}

export function date(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(v.length === 10 ? `${v}T00:00:00` : v);
  return isNaN(d.getTime()) ? v : d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}

export function dateTime(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(v);
  return isNaN(d.getTime()) ? v : d.toLocaleString("en-GB", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function relative(v: string | null | undefined): string {
  if (!v) return "—";
  const diff = (Date.now() - new Date(v).getTime()) / 1000;
  if (diff < 60) return "just now";
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} h ago`;
  return `${Math.floor(diff / 86400)} d ago`;
}

export function humanize(s: string | null | undefined): string {
  if (!s) return "—";
  return s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

export function todayISO(offsetDays = 0): string {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  return d.toISOString().slice(0, 10);
}

export type Tone = "success" | "warning" | "danger" | "info" | "neutral" | "brand" | "violet" | "teal";

const TONES: Record<string, Tone> = {};
const set = (tone: Tone, keys: string[]) => keys.forEach((k) => (TONES[k] = tone));
// Shipment journey: each stage has its own colour.
set("brand", ["booking_confirmed", "draft", "new", "open", "submitted"]);
set("violet", ["pre_transit", "pickup_scheduled", "scheduled", "assigned", "requested", "pending_approval", "under_review", "quotation_in_progress", "qualification", "contacted"]);
set("info", ["picked_up", "received_origin_facility", "processing_origin", "dispatched", "in_transit", "arrived_destination_facility", "en_route", "in_progress",
  "under_investigation", "issued", "sent", "quotation_sent"]);
set("warning", ["customs_clearance_required", "documents_pending", "documents_submitted", "info_requested", "partially_paid", "awaiting_customer", "awaiting_info",
  "follow_up_required", "on_hold", "medium", "pending", "queued", "logged_only", "partially_approved", "unreconciled", "delivery_attempted", "return_in_progress", "customs"]);
set("teal", ["out_for_delivery", "customs_cleared", "cleared", "delivery", "approved", "accepted", "converted"]);
set("success", ["delivered", "paid", "collected", "resolved", "closed", "reconciled", "active", "fulfilled", "low", "terminal"]);
set("danger", ["customs_hold", "hold", "overdue", "failed", "rejected", "delivery_exception", "void", "cancelled", "lost", "high", "urgent", "returned", "expired",
  "dismissed", "exception", "withdrawn"]);

/** Consistent meaning for status colours across the app. */
export function statusTone(status: string | null | undefined): Tone {
  return TONES[(status || "").toLowerCase()] ?? "neutral";
}

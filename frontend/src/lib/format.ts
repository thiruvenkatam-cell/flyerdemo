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

type Tone = "success" | "warning" | "danger" | "info" | "neutral" | "brand";

/** Consistent meaning for status colours across the app. */
export function statusTone(status: string | null | undefined): Tone {
  const s = (status || "").toLowerCase();
  if (["delivered", "paid", "accepted", "converted", "approved", "cleared", "customs_cleared", "collected", "resolved", "closed", "reconciled", "sent", "active", "fulfilled"].includes(s)) return "success";
  if (["customs_hold", "hold", "overdue", "failed", "rejected", "delivery_exception", "void", "cancelled", "lost", "high", "urgent", "returned", "expired", "dismissed"].includes(s)) return "danger";
  if (["pending_approval", "partially_paid", "delivery_attempted", "info_requested", "documents_pending", "awaiting_customer", "follow_up_required", "pending_approval", "requested", "medium", "on_hold", "pending", "queued", "return_in_progress", "logged_only", "partially_approved", "unreconciled"].includes(s)) return "warning";
  if (["in_transit", "dispatched", "out_for_delivery", "picked_up", "in_progress", "under_investigation", "under_review", "issued", "en_route", "assigned", "arrived_destination_facility", "customs_clearance_required"].includes(s)) return "info";
  if (["draft", "new", "open", "scheduled", "booking_confirmed", "pickup_scheduled", "submitted"].includes(s)) return "brand";
  return "neutral";
}

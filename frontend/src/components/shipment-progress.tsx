"use client";

import { AlertTriangle, Check, ClipboardCheck, FileCheck2, Home, Package, Plane, Truck } from "lucide-react";
import { cn } from "@/lib/cn";

const STAGES = [
  { label: "Booked", icon: ClipboardCheck },
  { label: "Collected", icon: Package },
  { label: "In transit", icon: Plane },
  { label: "Customs", icon: FileCheck2 },
  { label: "Out for delivery", icon: Truck },
  { label: "Delivered", icon: Home },
];

const BY_CODE: Record<string, number> = {
  booking_confirmed: 0, pickup_scheduled: 0,
  picked_up: 1, received_origin_facility: 1, processing_origin: 1,
  dispatched: 2, in_transit: 2, arrived_destination_facility: 2,
  customs_clearance_required: 3, customs_hold: 3, customs_cleared: 3,
  out_for_delivery: 4, delivery_attempted: 4, delivery_exception: 4,
  delivered: 5,
};
const BY_CATEGORY: Record<string, number> = { pre_transit: 0, in_transit: 2, customs: 3, delivery: 4, terminal: 5 };
const PROBLEM = new Set(["customs_hold", "delivery_attempted", "delivery_exception", "return_in_progress", "returned", "cancelled"]);

/** Visual journey from booking to delivery. Highlights problems (holds, failed attempts, returns) in red. */
export function ShipmentProgress({ code, category, compact }: { code?: string | null; category?: string | null; compact?: boolean }) {
  const c = code ?? "";
  if (c === "cancelled") return <p className="flex items-center gap-2 rounded-xl bg-danger-bg px-3 py-2 text-sm text-danger"><AlertTriangle className="h-4 w-4" /> This shipment was cancelled.</p>;
  if (c === "returned" || c === "return_in_progress")
    return <p className="flex items-center gap-2 rounded-xl bg-warning-bg px-3 py-2 text-sm text-warning"><AlertTriangle className="h-4 w-4" /> {c === "returned" ? "Returned to sender." : "Being returned to sender."}</p>;
  const current = BY_CODE[c] ?? BY_CATEGORY[category ?? ""] ?? 0;
  const problem = PROBLEM.has(c);
  const done = current === 5;

  if (compact) {
    const pct = Math.round((current / (STAGES.length - 1)) * 100);
    return (
      <div className="w-full" aria-label={`Progress: ${STAGES[current].label}`}>
        <div className="h-1.5 w-full overflow-hidden rounded-full bg-neutral-bg">
          <div className={cn("h-full rounded-full transition-all", problem ? "bg-rose-500" : done ? "bg-emerald-500" : "bg-gradient-to-r from-indigo-500 via-sky-500 to-teal-400")} style={{ width: `${Math.max(pct, 6)}%` }} />
        </div>
      </div>
    );
  }

  return (
    <ol className="flex w-full items-start" aria-label="Shipment progress">
      {STAGES.map((s, i) => {
        const reached = i < current || (i === current && !problem) || done;
        const isCurrent = i === current && !done;
        const Icon = reached && !isCurrent ? Check : s.icon;
        return (
          <li key={s.label} className="relative flex flex-1 flex-col items-center text-center" aria-current={isCurrent ? "step" : undefined}>
            {i > 0 && <span className={cn("absolute right-1/2 top-[18px] h-1 w-full -translate-y-1/2 rounded-full", i <= current ? (problem && i === current ? "bg-rose-300" : "bg-gradient-to-r from-indigo-500 to-sky-500") : "bg-neutral-bg")} aria-hidden />}
            <span className={cn("relative z-10 inline-flex h-9 w-9 items-center justify-center rounded-full border-2 transition-colors",
              done ? "border-emerald-500 bg-emerald-500 text-white"
                : isCurrent && problem ? "border-rose-500 bg-rose-500 text-white ring-4 ring-rose-500/20"
                  : isCurrent ? "border-sky-500 bg-sky-500 text-white ring-4 ring-sky-500/20"
                    : reached ? "border-indigo-500 bg-indigo-500 text-white" : "border-border bg-surface text-muted")}>
              {isCurrent && problem ? <AlertTriangle className="h-4 w-4" aria-hidden /> : <Icon className="h-4 w-4" aria-hidden />}
            </span>
            <span className={cn("mt-1.5 hidden text-[11px] leading-tight sm:block", isCurrent ? "font-semibold text-text" : reached ? "text-text" : "text-muted")}>{s.label}</span>
          </li>
        );
      })}
    </ol>
  );
}

"use client";

import { ArrowRight, FileWarning, PackageCheck, Plane, PlusCircle, Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { ShipmentProgress } from "@/components/shipment-progress";
import { Card, EmptyState, ErrorBox, Input, Spinner, Stat, StatusBadge } from "@/components/ui";
import { qs, type Page } from "@/lib/api";
import { usePortal } from "@/lib/auth";
import { date } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/hooks";

type S = { id: string; reference: string; tracking_number: string; status: string; status_category: string; status_code: string; origin: string; destination: string;
  consignee_name: string; package_count: number; estimated_delivery_to: string | null; delivered_at: string | null; created_at: string };

export default function PortalHome() {
  const { user } = usePortal();
  const [q, setQ] = useState("");
  const [active, setActive] = useState(true);
  const dq = useDebounced(q);
  const { data, error, loading } = useApi<Page<S>>(`/portal/shipments${qs({ q: dq, active_only: active || undefined, page_size: 50 })}`);
  const { data: all } = useApi<Page<S>>("/portal/shipments?page_size=200");
  const items = all?.items ?? [];
  const moving = items.filter((s) => !s.delivered_at && !["cancelled", "returned"].includes(s.status_code)).length;
  const customs = items.filter((s) => s.status_category === "customs").length;
  const delivered = items.filter((s) => s.delivered_at).length;
  const canBook = user?.accounts.some((a) => a.can_book);

  return (
    <>
      <section className="brand-gradient animate-in relative mb-6 overflow-hidden rounded-3xl p-6 text-white shadow-pop sm:p-8">
        <div className="pointer-events-none absolute -right-10 -top-10 h-56 w-56 rounded-full bg-sky-400/30 blur-3xl" aria-hidden />
        <Plane className="pointer-events-none absolute bottom-4 right-6 h-24 w-24 -rotate-12 text-white/10" aria-hidden />
        <div className="relative flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-sm text-white/70">Welcome back</p>
            <h1 className="text-2xl font-bold sm:text-3xl">Hello, {user?.full_name.split(" ")[0]} 👋</h1>
            <p className="mt-1 text-sm text-white/75">Here are your shipments with Flyer Worldwide Express.</p>
          </div>
          {canBook && <Link href="/portal/book" className="inline-flex items-center gap-2 self-start rounded-full bg-white px-5 py-2.5 text-sm font-semibold text-brand shadow-lg hover:bg-sky-50 sm:self-auto"><PlusCircle className="h-4 w-4" /> Book a shipment</Link>}
        </div>
      </section>

      <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Stat icon={Plane} accent="sky" label="On the way" value={moving} hint="Not yet delivered" />
        <Stat icon={FileWarning} accent="amber" label="In customs" value={customs} hint={customs ? "Check for document requests" : "Nothing waiting"} tone={customs ? "warning" : undefined} />
        <Stat icon={PackageCheck} accent="emerald" label="Delivered" value={delivered} hint="All time" />
      </div>

      <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted" aria-hidden />
          <Input aria-label="Search shipments" placeholder="Search reference, tracking number or city" className="rounded-full pl-9" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div role="tablist" className="flex rounded-full border border-border bg-surface p-1 shadow-card">
          {[["In progress", true], ["All shipments", false]].map(([label, val]) => (
            <button key={String(label)} role="tab" aria-selected={active === val} onClick={() => setActive(val as boolean)}
              className={`rounded-full px-4 py-1.5 text-sm ${active === val ? "bg-brand font-medium text-white dark:text-[#0b1020]" : "text-muted hover:text-text"}`}>{label as string}</button>
          ))}
        </div>
      </div>

      {error ? <ErrorBox error={error} /> : loading && !data ? <Spinner /> : !data || data.items.length === 0 ? (
        <Card><EmptyState title={active ? "Nothing on the move right now" : "No shipments yet"}>{active ? "Switch to “All shipments” to see completed deliveries." : "When you book with us, your shipments will appear here."}</EmptyState></Card>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2">{data.items.map((s) => (
          <li key={s.id}><Link href={`/portal/shipments/${s.id}`} className="group block rounded-2xl border border-border bg-surface p-5 shadow-card transition-all hover:-translate-y-0.5 hover:border-ring/40 hover:shadow-pop">
            <div className="flex items-start justify-between gap-2">
              <div><p className="font-semibold">{s.reference}</p><p className="tabular text-xs text-muted">{s.tracking_number}</p></div>
              <StatusBadge status={s.status_code} label={s.status} />
            </div>
            <div className="my-4 flex items-center gap-2 text-sm">
              <span className="truncate font-medium">{s.origin}</span><ArrowRight className="h-4 w-4 shrink-0 text-muted" aria-hidden /><span className="truncate font-medium">{s.destination}</span>
            </div>
            <ShipmentProgress compact code={s.status_code} category={s.status_category} />
            <p className="mt-3 text-xs text-muted">To {s.consignee_name} · {s.delivered_at ? `Delivered ${date(s.delivered_at)}` : s.estimated_delivery_to ? `Expected by ${date(s.estimated_delivery_to)} (estimate)` : `Booked ${date(s.created_at)}`}</p>
          </Link></li>
        ))}</ul>
      )}
    </>
  );
}

"use client";

import Link from "next/link";
import { useState } from "react";
import { Card, EmptyState, ErrorBox, Input, PageHeader, Spinner, StatusBadge } from "@/components/ui";
import { qs, type Page } from "@/lib/api";
import { date } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/hooks";

type S = { id: string; reference: string; tracking_number: string; status: string; status_category: string; origin: string; destination: string; consignee_name: string; package_count: number;
  estimated_delivery_to: string | null; delivered_at: string | null; created_at: string };

export default function PortalHome() {
  const [q, setQ] = useState("");
  const [active, setActive] = useState(true);
  const dq = useDebounced(q);
  const { data, error, loading } = useApi<Page<S>>(`/portal/shipments${qs({ q: dq, active_only: active || undefined, page_size: 50 })}`);
  return (
    <>
      <PageHeader title="Your shipments" />
      <div className="mb-3 flex flex-col gap-2 sm:flex-row sm:items-center">
        <Input aria-label="Search shipments" placeholder="Search reference, tracking no. or city" value={q} onChange={(e) => setQ(e.target.value)} />
        <label className="flex shrink-0 items-center gap-2 text-sm"><input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} /> In progress only</label>
      </div>
      {error ? <ErrorBox error={error} /> : loading && !data ? <Spinner /> : !data || data.items.length === 0 ? <Card><EmptyState title="No shipments found">Untick “In progress only” to see completed shipments.</EmptyState></Card> : (
        <ul className="grid gap-2">{data.items.map((s) => (
          <li key={s.id}><Link href={`/portal/shipments/${s.id}`} className="block rounded-lg border border-border bg-surface p-3 transition-colors hover:border-ring">
            <div className="flex flex-wrap items-center justify-between gap-2"><div><span className="font-medium">{s.reference}</span> <span className="tabular text-xs text-muted">{s.tracking_number}</span></div>
              <StatusBadge status={s.delivered_at ? "delivered" : s.status_category} label={s.status} /></div>
            <p className="mt-1 text-sm">{s.origin} → {s.destination} · to {s.consignee_name}</p>
            <p className="text-xs text-muted">{s.delivered_at ? `Delivered ${date(s.delivered_at)}` : s.estimated_delivery_to ? `Estimated by ${date(s.estimated_delivery_to)} (estimate)` : `Booked ${date(s.created_at)}`}</p>
          </Link></li>
        ))}</ul>
      )}
    </>
  );
}

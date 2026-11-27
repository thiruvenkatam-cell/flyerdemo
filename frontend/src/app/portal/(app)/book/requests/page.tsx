"use client";

import { Card, EmptyState, ErrorBox, LinkButton, PageHeader, Spinner, StatusBadge } from "@/components/ui";
import { dateTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type B = { id: string; reference: string; status: string; destination: string; package_count: number; created_at: string; cancel_reason: string | null };

export default function Requests() {
  const { data, error, loading } = useApi<B[]>("/portal/bookings");
  return (
    <>
      <PageHeader title="My booking requests" actions={<LinkButton href="/portal/book">New request</LinkButton>} />
      {error ? <ErrorBox error={error} /> : loading || !data ? <Spinner /> : data.length === 0 ? <Card><EmptyState title="No booking requests yet" /></Card> : (
        <Card bodyClassName="p-0"><ul className="divide-y divide-border">{data.map((b) => (
          <li key={b.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
            <div><b>{b.reference}</b> · {b.destination} · {b.package_count} pcs<div className="text-xs text-muted">{dateTime(b.created_at)}{b.cancel_reason ? ` · ${b.cancel_reason}` : ""}</div></div>
            <StatusBadge status={b.status} label={b.status === "requested" ? "Awaiting confirmation" : undefined} />
          </li>
        ))}</ul></Card>
      )}
    </>
  );
}

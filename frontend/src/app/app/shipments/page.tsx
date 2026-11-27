"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { DataTable } from "@/components/data-table";
import { PageHeader, StatusBadge } from "@/components/ui";
import { date, relative } from "@/lib/format";
import { useReference } from "@/lib/reference";

type Row = { id: string; reference: string; tracking_number: string; customer_name: string; destination: string; current_status: string; status_label: string; customs_status: string;
  package_count: number; actual_weight_kg: string; estimated_delivery_to: string | null; last_event_at: string | null; created_at: string; carrier_tracking_number: string | null };

function Shipments() {
  const { ref } = useReference();
  const sp = useSearchParams();
  return (
    <>
      <PageHeader title="Shipments" crumbs={[{ label: "Operations" }, { label: "Shipments" }]} subtitle="Every shipment is created by confirming a booking." />
      <DataTable<Row> endpoint="/shipments" rowHref={(r) => `/app/shipments/${r.id}`} searchPlaceholder="Reference, tracking no., carrier ref, customer, city"
        extraParams={{ overdue: sp.get("overdue") ? true : undefined }}
        filters={[
          { name: "category", label: "Stage", options: [["pre_transit", "Pre-transit"], ["in_transit", "In transit"], ["customs", "Customs"], ["delivery", "Delivery"], ["exception", "Exception"], ["terminal", "Completed"]].map(([v, l]) => ({ value: v, label: l })) },
          { name: "status", label: "Status", options: (ref?.statuses || []).map((s) => ({ value: s.code, label: s.label })) },
        ]}
        columns={[
          { key: "ref", header: "Shipment", sort: "reference", render: (r) => <><div className="font-medium">{r.reference}</div><div className="text-xs text-muted">{r.tracking_number}</div></> },
          { key: "cust", header: "Customer", render: (r) => r.customer_name },
          { key: "dest", header: "Destination", mobileHidden: true, render: (r) => r.destination },
          { key: "status", header: "Status", sort: "current_status", render: (r) => <StatusBadge status={r.current_status} label={r.status_label} /> },
          { key: "eta", header: "ETA", sort: "estimated_delivery_to", mobileHidden: true, render: (r) => <span className={r.estimated_delivery_to && r.estimated_delivery_to < new Date().toISOString().slice(0, 10) && !["delivered", "returned", "cancelled"].includes(r.current_status) ? "font-medium text-danger" : ""}>{date(r.estimated_delivery_to)}</span> },
          { key: "last", header: "Last update", sort: "last_event_at", mobileHidden: true, render: (r) => relative(r.last_event_at) },
          { key: "pcs", header: "Pcs / kg", mobileHidden: true, render: (r) => <span className="tabular">{r.package_count} / {r.actual_weight_kg}</span> },
        ]} />
    </>
  );
}

export default function Page() { return <Suspense><Shipments /></Suspense>; }

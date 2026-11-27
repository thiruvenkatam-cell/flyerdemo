"use client";

import { DataTable } from "@/components/data-table";
import { PageHeader, StatusBadge } from "@/components/ui";
import { date, relative } from "@/lib/format";

type Row = { id: string; reference: string; customer_name: string; destination: string; current_status: string; status_label: string; estimated_delivery_to: string | null; last_event_at: string | null };

export default function Delivery() {
  return (
    <>
      <PageHeader title="Delivery & Proof of Delivery" crumbs={[{ label: "Operations" }, { label: "Delivery" }]}
        subtitle="Shipments in the delivery stage. Open a shipment → “Pickup & delivery” to record an attempt with recipient name and photo/signature evidence." />
      <DataTable<Row> endpoint="/shipments" extraParams={{ category: "delivery,customs" }} rowHref={(r) => `/app/shipments/${r.id}`} defaultSort="estimated_delivery_to"
        columns={[
          { key: "ref", header: "Shipment", render: (r) => <span className="font-medium">{r.reference}</span> },
          { key: "cust", header: "Customer", render: (r) => r.customer_name },
          { key: "dest", header: "Destination", render: (r) => r.destination },
          { key: "status", header: "Status", render: (r) => <StatusBadge status={r.current_status} label={r.status_label} /> },
          { key: "eta", header: "ETA", sort: "estimated_delivery_to", render: (r) => date(r.estimated_delivery_to) },
          { key: "last", header: "Last update", mobileHidden: true, render: (r) => relative(r.last_event_at) },
        ]} />
    </>
  );
}

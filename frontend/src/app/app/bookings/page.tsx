"use client";

import { Plus } from "lucide-react";
import { DataTable } from "@/components/data-table";
import { LinkButton, PageHeader, StatusBadge } from "@/components/ui";
import { useStaff } from "@/lib/auth";
import { BOOKING_STATUSES } from "@/lib/constants";
import { dateTime } from "@/lib/format";

type Row = { id: string; reference: string; customer_name: string; destination_city: string; destination_country: string; status: string; source: string; package_count: number; actual_weight_kg: string; created_at: string; shipment: { reference: string } | null };

export default function Bookings() {
  const { can } = useStaff();
  return (
    <>
      <PageHeader title="Bookings" crumbs={[{ label: "Operations" }, { label: "Bookings" }]} actions={can("bookings.manage") && <LinkButton href="/app/bookings/new"><Plus className="h-4 w-4" /> New booking</LinkButton>} />
      <DataTable<Row> endpoint="/bookings" rowHref={(r) => `/app/bookings/${r.id}`}
        filters={[{ name: "status", label: "Status", options: BOOKING_STATUSES.map((s) => ({ value: s, label: s === "requested" ? "requested (portal)" : s })) }]}
        columns={[
          { key: "ref", header: "Reference", sort: "reference", render: (r) => <span className="font-medium">{r.reference}</span> },
          { key: "cust", header: "Customer", render: (r) => r.customer_name },
          { key: "dest", header: "Destination", mobileHidden: true, render: (r) => `${r.destination_city}, ${r.destination_country}` },
          { key: "pcs", header: "Pieces / kg", mobileHidden: true, render: (r) => <span className="tabular">{r.package_count} / {r.actual_weight_kg}</span> },
          { key: "status", header: "Status", sort: "status", render: (r) => <><StatusBadge status={r.status} />{r.source === "portal" && <span className="ml-1 text-xs text-muted">portal</span>}</> },
          { key: "shp", header: "Shipment", mobileHidden: true, render: (r) => r.shipment?.reference ?? "—" },
          { key: "created", header: "Created", sort: "created_at", mobileHidden: true, render: (r) => dateTime(r.created_at) },
        ]} />
    </>
  );
}

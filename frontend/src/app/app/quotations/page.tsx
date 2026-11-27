"use client";

import { Plus } from "lucide-react";
import { DataTable } from "@/components/data-table";
import { LinkButton, PageHeader, StatusBadge } from "@/components/ui";
import { useStaff } from "@/lib/auth";
import { QUOTE_STATUSES } from "@/lib/constants";
import { date, money } from "@/lib/format";

type Row = { id: string; reference: string; customer_name: string; destination_city: string | null; destination_country: string; chargeable_weight_kg: string; total: string; currency: string; status: string; valid_until: string; created_at: string };

export default function Quotations() {
  const { can } = useStaff();
  return (
    <>
      <PageHeader title="Quotations" crumbs={[{ label: "Sales" }, { label: "Quotations" }]} actions={can("quotations.manage") && <LinkButton href="/app/quotations/new"><Plus className="h-4 w-4" /> New quotation</LinkButton>} />
      <DataTable<Row> endpoint="/quotations" rowHref={(r) => `/app/quotations/${r.id}`}
        filters={[{ name: "status", label: "Status", options: QUOTE_STATUSES.map((s) => ({ value: s, label: s.replace(/_/g, " ") })) }]}
        columns={[
          { key: "ref", header: "Reference", sort: "reference", render: (r) => <span className="font-medium">{r.reference}</span> },
          { key: "cust", header: "Customer", render: (r) => r.customer_name },
          { key: "dest", header: "Destination", mobileHidden: true, render: (r) => `${r.destination_city ?? ""} ${r.destination_country}` },
          { key: "wt", header: "Chargeable", mobileHidden: true, render: (r) => <span className="tabular">{r.chargeable_weight_kg} kg</span> },
          { key: "total", header: "Total", sort: "total", className: "text-right", render: (r) => <span className="tabular">{money(r.total, r.currency)}</span> },
          { key: "status", header: "Status", sort: "status", render: (r) => <StatusBadge status={r.status} /> },
          { key: "valid", header: "Valid until", sort: "valid_until", mobileHidden: true, render: (r) => date(r.valid_until) },
        ]} />
    </>
  );
}

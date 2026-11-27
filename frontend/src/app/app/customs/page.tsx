"use client";

import { DataTable } from "@/components/data-table";
import { Badge, Card, EmptyState, PageHeader, StatusBadge } from "@/components/ui";
import { useStaff } from "@/lib/auth";
import { CUSTOMS_STATUSES } from "@/lib/constants";
import { dateTime, humanize } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useReference } from "@/lib/reference";

type Row = { shipment_id: string; shipment_reference: string; customer_name: string; destination: string; status: string; hold_reason: string | null; open_document_requests: number; updated_at: string };
type Req = { id: string; destination_country: string | null; service_id: string | null; document_type_code: string; is_mandatory: boolean; min_declared_value: string | null; notes: string | null; is_active: boolean };

export default function Customs() {
  const { can } = useStaff();
  const { ref } = useReference();
  const { data: reqs } = useApi<Req[]>("/config/customs-requirements");
  return (
    <>
      <PageHeader title="Customs & Documents" crumbs={[{ label: "Operations" }, { label: "Customs" }]} subtitle="Open customs work. The CRM records clearance progress; it cannot guarantee clearance." />
      <DataTable<Row & { id: string }> endpoint="/customs" search={false} rowHref={(r) => `/app/shipments/${r.shipment_id}`}
        filters={[{ name: "status", label: "Status", options: CUSTOMS_STATUSES.map((s) => ({ value: s, label: humanize(s) })) }]}
        emptyTitle="No open customs work"
        columns={[
          { key: "ref", header: "Shipment", render: (r) => <span className="font-medium">{r.shipment_reference}</span> },
          { key: "cust", header: "Customer", render: (r) => r.customer_name },
          { key: "dest", header: "Destination", mobileHidden: true, render: (r) => r.destination },
          { key: "status", header: "Customs status", render: (r) => <><StatusBadge status={r.status} />{r.hold_reason && <div className="text-xs text-danger">{r.hold_reason}</div>}</> },
          { key: "req", header: "Open doc requests", render: (r) => r.open_document_requests ? <Badge tone="warning">{r.open_document_requests}</Badge> : "—" },
          { key: "upd", header: "Updated", mobileHidden: true, render: (r) => dateTime(r.updated_at) },
        ]} />
      <div className="mt-6">
        <Card title="Destination document checklists" bodyClassName="p-0" actions={can("settings.manage") && <a className="text-sm text-brand hover:underline" href="/app/settings?tab=customs">Configure</a>}>
          {!reqs ? null : reqs.length === 0 ? <EmptyState title="No requirements configured">Add destination-specific requirements in System Settings.</EmptyState> : (
            <table className="w-full text-sm"><thead><tr className="bg-surface-2 text-left text-xs text-muted"><th className="px-3 py-2">Destination</th><th className="px-3 py-2">Document</th><th className="px-3 py-2">Mandatory</th><th className="px-3 py-2">Notes</th></tr></thead>
              <tbody>{reqs.filter((r) => r.is_active).map((r) => <tr key={r.id} className="border-t border-border"><td className="px-3 py-2">{r.destination_country ?? "All"}</td>
                <td className="px-3 py-2">{ref?.document_types.find((d) => d.code === r.document_type_code)?.name ?? r.document_type_code}</td><td className="px-3 py-2">{r.is_mandatory ? "Yes" : "If applicable"}</td><td className="px-3 py-2 text-muted">{r.notes}</td></tr>)}</tbody></table>
          )}
        </Card>
      </div>
    </>
  );
}

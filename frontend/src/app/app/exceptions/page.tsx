"use client";

import { RefreshCw } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { DataTable } from "@/components/data-table";
import { apiErrors } from "@/components/form-helpers";
import { UserSelect } from "@/components/pickers";
import { Alert, Badge, Button, Dialog, Field, PageHeader, Person, Select, StatusBadge, Textarea, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { EXCEPTION_KINDS } from "@/lib/constants";
import { dateTime, humanize } from "@/lib/format";

type Row = { id: string; shipment_id: string; shipment_reference: string; kind: string; severity: string; status: string; detail: string; source: string; detected_at: string; assigned_to_id: string | null; assigned_to_name: string | null; resolution_note: string | null };

export default function Exceptions() {
  const { can } = useStaff();
  const toast = useToast();
  const [key, setKey] = useState(0);
  const [sel, setSel] = useState<Row | null>(null);
  const [f, setF] = useState({ status: "", assigned_to_id: "", resolution_note: "" });
  const [err, setErr] = useState<string | null>(null);
  const manage = can("exceptions.manage");
  return (
    <>
      <PageHeader title="Tracking & Exceptions" crumbs={[{ label: "Operations" }, { label: "Exceptions" }]} subtitle="Stale tracking, ETA breaches, customs holds, failed deliveries, carrier API failures and conflicting events."
        actions={manage && <Button variant="secondary" onClick={async () => { const r = await api<Record<string, number>>("/exceptions/scan", { method: "POST" }); toast("info", `Scan complete: ${Object.entries(r).map(([k, v]) => `${v} ${k.replace(/_/g, " ")}`).join(", ")}`); setKey((k) => k + 1); }}><RefreshCw className="h-4 w-4" /> Run detection now</Button>} />
      <DataTable<Row> endpoint="/exceptions" search={false} reloadKey={key}
        filters={[{ name: "status", label: "Status", options: [{ value: "open,in_progress", label: "Open" }, { value: "resolved,dismissed", label: "Closed" }] }, { name: "kind", label: "Type", options: EXCEPTION_KINDS.map((k) => ({ value: k, label: humanize(k) })) }]}
        columns={[
          { key: "kind", header: "Exception", render: (r) => <><div className="font-medium">{humanize(r.kind)}</div><div className="text-xs text-muted">{r.detail}</div></> },
          { key: "shp", header: "Shipment", render: (r) => <Link onClick={(e) => e.stopPropagation()} className="text-brand hover:underline" href={`/app/shipments/${r.shipment_id}`}>{r.shipment_reference}</Link> },
          { key: "sev", header: "Severity", sort: "severity", render: (r) => <StatusBadge status={r.severity} /> },
          { key: "status", header: "Status", render: (r) => <StatusBadge status={r.status} /> },
          { key: "who", header: "Assigned", mobileHidden: true, render: (r) => r.assigned_to_name ? <Person name={r.assigned_to_name} /> : <Badge tone="warning">Unassigned</Badge> },
          { key: "at", header: "Detected", sort: "detected_at", mobileHidden: true, render: (r) => <><div>{dateTime(r.detected_at)}</div><div className="text-xs text-muted">{r.source}</div></> },
          { key: "act", header: "", render: (r) => manage && ["open", "in_progress"].includes(r.status) ? <Button size="sm" variant="secondary" onClick={(e) => { e.stopPropagation(); setSel(r); setErr(null); setF({ status: r.status, assigned_to_id: r.assigned_to_id ?? "", resolution_note: "" }); }}>Handle</Button> : null },
        ]} />
      <Dialog open={!!sel} onClose={() => setSel(null)} title={`${humanize(sel?.kind)} — ${sel?.shipment_reference ?? ""}`} footer={<><Button variant="secondary" onClick={() => setSel(null)}>Cancel</Button>
        <Button onClick={async () => { setErr(null); try { await api(`/exceptions/${sel!.id}`, { method: "PATCH", body: { status: f.status, assigned_to_id: f.assigned_to_id || null, resolution_note: f.resolution_note || null } }); toast("success", "Exception updated"); setSel(null); setKey((k) => k + 1); } catch (e) { setErr(apiErrors(e).general); } }}>Save</Button></>}>
        <div className="grid gap-3">
          {err && <Alert tone="danger">{err}</Alert>}
          <p className="text-sm text-muted">{sel?.detail}</p>
          <Field label="Assign to"><UserSelect permission="exceptions.manage" value={f.assigned_to_id} onChange={(x) => setF({ ...f, assigned_to_id: x })} /></Field>
          <Field label="Status"><Select value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}><option value="open">Open</option><option value="in_progress">In progress</option><option value="resolved">Resolved</option><option value="dismissed">Dismissed</option></Select></Field>
          {["resolved", "dismissed"].includes(f.status) && <Field label="Resolution note" required><Textarea value={f.resolution_note} onChange={(e) => setF({ ...f, resolution_note: e.target.value })} /></Field>}
          <Alert tone="info">Resolving an exception does not change the shipment status. Record a tracking event on the shipment if it moved.</Alert>
        </div>
      </Dialog>
    </>
  );
}

"use client";

import { Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { DataTable } from "@/components/data-table";
import { apiErrors } from "@/components/form-helpers";
import { CustomerPicker, UserSelect, type Customer } from "@/components/pickers";
import { Alert, Badge, Button, Dialog, Field, Input, PageHeader, Person, Select, StatusBadge, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { TICKET_CATEGORIES, TICKET_STATUSES } from "@/lib/constants";
import { dateTime, humanize } from "@/lib/format";

type Row = { id: string; reference: string; subject: string; customer_name: string; category: string; priority: string; status: string; assigned_to_name: string | null; due_at: string | null; overdue: boolean; source: string; created_at: string };

export default function Tickets() {
  const { can } = useStaff();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [cust, setCust] = useState<Customer | null>(null);
  const [v, setV] = useState({ category: "tracking_enquiry", priority: "normal", subject: "", description: "", source: "phone", assigned_to_id: "", shipment_ref: "" });
  const [err, setErr] = useState<string | null>(null);
  const create = async () => {
    if (!cust) { setErr("Select a customer"); return; }
    setErr(null);
    try {
      let shipment_id: string | null = null;
      if (v.shipment_ref.trim()) {
        const hits = await api<{ type: string; id: string; title: string }[]>(`/search?q=${encodeURIComponent(v.shipment_ref.trim())}`);
        shipment_id = hits.find((h) => h.type === "shipment")?.id ?? null;
        if (!shipment_id) throw new Error("Shipment not found");
      }
      const t = await api<{ id: string }>("/tickets", { body: { customer_id: cust.id, shipment_id, category: v.category, priority: v.priority, subject: v.subject, description: v.description, source: v.source, assigned_to_id: v.assigned_to_id || null } });
      router.push(`/app/tickets/${t.id}`);
    } catch (e) { setErr(apiErrors(e).general); }
  };
  return (
    <>
      <PageHeader title="Support Tickets" crumbs={[{ label: "Support" }, { label: "Tickets" }]} actions={can("tickets.manage") && <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" /> New ticket</Button>} />
      <DataTable<Row> endpoint="/tickets" rowHref={(r) => `/app/tickets/${r.id}`}
        filters={[{ name: "status", label: "Status", options: TICKET_STATUSES.map((s) => ({ value: s, label: humanize(s) })) }, { name: "category", label: "Category", options: TICKET_CATEGORIES.map((c) => ({ value: c, label: humanize(c) })) }]}
        columns={[
          { key: "ref", header: "Ticket", render: (r) => <><div className="font-medium">{r.reference}</div><div className="text-xs text-muted">{r.subject}</div></> },
          { key: "cust", header: "Customer", render: (r) => r.customer_name },
          { key: "cat", header: "Category", mobileHidden: true, render: (r) => humanize(r.category) },
          { key: "pri", header: "Priority", sort: "priority", render: (r) => <StatusBadge status={r.priority === "normal" ? "neutral" : r.priority} label={r.priority} /> },
          { key: "st", header: "Status", sort: "status", render: (r) => <StatusBadge status={r.status} /> },
          { key: "who", header: "Assigned", mobileHidden: true, render: (r) => <Person name={r.assigned_to_name} /> },
          { key: "due", header: "Due", sort: "due_at", mobileHidden: true, render: (r) => r.overdue ? <Badge tone="danger">Overdue</Badge> : dateTime(r.due_at) },
        ]} />
      <Dialog open={open} onClose={() => setOpen(false)} title="New support ticket" wide footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button onClick={create} disabled={!v.subject || !v.description}>Create</Button></>}>
        <div className="grid gap-3 sm:grid-cols-2">
          {err && <div className="sm:col-span-2"><Alert tone="danger">{err}</Alert></div>}
          <div className="sm:col-span-2"><CustomerPicker required value={cust} onChange={setCust} /></div>
          <Field label="Shipment reference (optional)"><Input placeholder="SHP-… or tracking no." value={v.shipment_ref} onChange={(e) => setV({ ...v, shipment_ref: e.target.value })} /></Field>
          <Field label="Category"><Select value={v.category} onChange={(e) => setV({ ...v, category: e.target.value })}>{TICKET_CATEGORIES.map((c) => <option key={c} value={c}>{humanize(c)}</option>)}</Select></Field>
          <Field label="Priority"><Select value={v.priority} onChange={(e) => setV({ ...v, priority: e.target.value })}>{["low", "normal", "high", "urgent"].map((p) => <option key={p} value={p}>{p}</option>)}</Select></Field>
          <Field label="Received via"><Select value={v.source} onChange={(e) => setV({ ...v, source: e.target.value })}><option value="phone">Phone</option><option value="email">Email</option><option value="staff">In person / other</option></Select></Field>
          <Field label="Assign to"><UserSelect permission="tickets.manage" value={v.assigned_to_id} onChange={(x) => setV({ ...v, assigned_to_id: x })} /></Field>
          <Field label="Subject" required className="sm:col-span-2"><Input value={v.subject} onChange={(e) => setV({ ...v, subject: e.target.value })} /></Field>
          <Field label="Description" required className="sm:col-span-2"><Textarea value={v.description} onChange={(e) => setV({ ...v, description: e.target.value })} /></Field>
        </div>
      </Dialog>
    </>
  );
}

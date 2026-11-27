"use client";

import { Plus } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { DataTable } from "@/components/data-table";
import { apiErrors } from "@/components/form-helpers";
import { CountrySelect, UserSelect } from "@/components/pickers";
import { Alert, Button, Dialog, Field, Input, PageHeader, Person, StatusBadge, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { date } from "@/lib/format";

import { LEAD_STATUSES } from "@/lib/constants";
type Row = { id: string; reference: string; contact_name: string; company_name: string | null; destination_city: string | null; destination_country: string | null; status: string; follow_up_date: string | null; assigned_to_name: string | null; source: string | null; created_at: string };

function Leads() {
  const { can } = useStaff();
  const router = useRouter();
  const sp = useSearchParams();
  const [open, setOpen] = useState(false);
  const [v, setV] = useState({ contact_name: "", company_name: "", email: "", phone: "", origin_country: "IN", origin_city: "", destination_country: "", destination_city: "", parcel_type: "", approx_weight_kg: "", source: "phone", follow_up_date: "", assigned_to_id: "", notes: "" });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const create = async () => {
    setBusy(true); setErr(null);
    const body = Object.fromEntries(Object.entries(v).map(([k, x]) => [k, x.trim() ? x.trim() : null]));
    try { const l = await api<{ id: string }>("/leads", { body }); router.push(`/app/leads/${l.id}`); } catch (e) { setErr(apiErrors(e).general); } finally { setBusy(false); }
  };
  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setV({ ...v, [k]: e.target.value });
  return (
    <>
      <PageHeader title="Leads & Enquiries" crumbs={[{ label: "Sales" }, { label: "Leads" }]} actions={can("leads.manage") && <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" /> New enquiry</Button>} />
      <DataTable<Row> endpoint="/leads" rowHref={(r) => `/app/leads/${r.id}`} extraParams={{ follow_up_due: sp.get("follow_up_due") ? true : undefined }}
        filters={[{ name: "status", label: "Status", options: LEAD_STATUSES.map((s) => ({ value: s, label: s.replace(/_/g, " ") })) }]}
        columns={[
          { key: "ref", header: "Reference", sort: "reference", render: (r) => <span className="font-medium">{r.reference}</span> },
          { key: "who", header: "Contact", render: (r) => <><div>{r.contact_name}</div><div className="text-xs text-muted">{r.company_name}</div></> },
          { key: "lane", header: "Destination", mobileHidden: true, render: (r) => r.destination_city ? `${r.destination_city}, ${r.destination_country}` : "—" },
          { key: "status", header: "Status", sort: "status", render: (r) => <StatusBadge status={r.status} /> },
          { key: "fu", header: "Follow-up", sort: "follow_up_date", render: (r) => <span className={r.follow_up_date && r.follow_up_date <= new Date().toISOString().slice(0, 10) && !["converted", "lost", "cancelled"].includes(r.status) ? "font-medium text-danger" : ""}>{date(r.follow_up_date)}</span> },
          { key: "owner", header: "Assigned", mobileHidden: true, render: (r) => <Person name={r.assigned_to_name} /> },
          { key: "src", header: "Source", mobileHidden: true, render: (r) => r.source ?? "—" },
        ]} />
      <Dialog open={open} onClose={() => setOpen(false)} title="New enquiry" wide footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button onClick={create} loading={busy} disabled={!v.contact_name.trim()}>Create enquiry</Button></>}>
        {err && <div className="mb-3"><Alert tone="danger">{err}</Alert></div>}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Contact name" required><Input value={v.contact_name} onChange={set("contact_name")} /></Field>
          <Field label="Company"><Input value={v.company_name} onChange={set("company_name")} /></Field>
          <Field label="Email"><Input value={v.email} onChange={set("email")} /></Field>
          <Field label="Phone"><Input value={v.phone} onChange={set("phone")} /></Field>
          <Field label="Origin country"><CountrySelect value={v.origin_country} onChange={(x) => setV({ ...v, origin_country: x })} /></Field>
          <Field label="Origin city"><Input value={v.origin_city} onChange={set("origin_city")} /></Field>
          <Field label="Destination country"><CountrySelect value={v.destination_country} onChange={(x) => setV({ ...v, destination_country: x })} /></Field>
          <Field label="Destination city"><Input value={v.destination_city} onChange={set("destination_city")} /></Field>
          <Field label="Parcel type"><Input placeholder="e.g. Documents, Home appliances" value={v.parcel_type} onChange={set("parcel_type")} /></Field>
          <Field label="Approx. weight (kg)"><Input inputMode="decimal" value={v.approx_weight_kg} onChange={set("approx_weight_kg")} /></Field>
          <Field label="Source"><Input value={v.source} onChange={set("source")} /></Field>
          <Field label="Follow-up date"><Input type="date" value={v.follow_up_date} onChange={set("follow_up_date")} /></Field>
          <Field label="Assign to"><UserSelect permission="leads.manage" value={v.assigned_to_id} onChange={(x) => setV({ ...v, assigned_to_id: x })} /></Field>
          <Field label="Notes" className="sm:col-span-2"><Textarea value={v.notes} onChange={set("notes")} /></Field>
        </div>
      </Dialog>
    </>
  );
}

export default function Page() { return <Suspense><Leads /></Suspense>; }

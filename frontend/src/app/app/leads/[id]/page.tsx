"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { use, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { UserSelect } from "@/components/pickers";
import { Alert, Avatar, Badge, Button, Card, Dialog, EmptyState, ErrorBox, Field, Input, KV, LinkButton, PageHeader, Select, Spinner, StatusBadge, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { date, dateTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { LEAD_STATUSES } from "@/lib/constants";

type Lead = { id: string; reference: string; customer_id: string | null; contact_name: string; company_name: string | null; email: string | null; phone: string | null; origin_country: string | null;
  origin_city: string | null; destination_country: string | null; destination_city: string | null; parcel_type: string | null; approx_weight_kg: string | null; dimensions_note: string | null;
  preferred_pickup_date: string | null; shipment_frequency: string | null; source: string | null; assigned_to_id: string | null; assigned_to_name: string | null; follow_up_date: string | null;
  status: string; lost_reason: string | null; notes: string | null; version: number; created_at: string;
  possible_duplicates: { id: string; code: string; display_name: string; email: string | null }[]; activities: { id: string; kind: string; body: string; occurred_at: string; actor_name: string | null }[] };

export default function LeadDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useStaff();
  const toast = useToast();
  const router = useRouter();
  const { data: l, error, loading, reload } = useApi<Lead>(`/leads/${id}`);
  const [note, setNote] = useState("");
  const [kind, setKind] = useState("call");
  const [err, setErr] = useState<string | null>(null);
  const [convertOpen, setConvertOpen] = useState(false);
  if (error) return <ErrorBox error={error} />;
  if (loading || !l) return <Spinner />;
  const manage = can("leads.manage");

  const patch = async (body: object) => {
    setErr(null);
    try { await api(`/leads/${id}`, { method: "PATCH", body: { version: l.version, ...body } }); toast("success", "Enquiry updated"); reload(); }
    catch (e) { setErr(apiErrors(e).general); }
  };
  const convert = async (existing?: string, allowDuplicate = false) => {
    setErr(null);
    try {
      const r = await api<{ customer_id: string }>(`/leads/${id}/convert`, { body: { existing_customer_id: existing ?? null, allow_duplicate: allowDuplicate } });
      toast("success", "Enquiry linked to customer");
      setConvertOpen(false);
      router.push(`/app/quotations/new?customer=${r.customer_id}&lead=${id}`);
    } catch (e) { setErr(apiErrors(e).general); setConvertOpen(false); }
  };

  return (
    <>
      <PageHeader title={`${l.reference} — ${l.contact_name}`} subtitle={l.company_name ?? undefined} crumbs={[{ label: "Leads", href: "/app/leads" }, { label: l.reference }]}
        actions={<>
          {l.customer_id && <LinkButton variant="secondary" href={`/app/customers/${l.customer_id}`}>Customer</LinkButton>}
          {manage && l.customer_id && can("quotations.manage") && <LinkButton href={`/app/quotations/new?customer=${l.customer_id}&lead=${l.id}`}>Create quotation</LinkButton>}
          {manage && !l.customer_id && can("customers.manage") && <Button onClick={() => setConvertOpen(true)}>Convert to customer</Button>}
        </>} />
      {err && <div className="mb-4"><Alert tone="danger">{err}</Alert></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="grid gap-4 lg:col-span-2">
          <Card title="Enquiry">
            <KV items={[["Status", <StatusBadge key="s" status={l.status} />], ["Email", l.email], ["Phone", l.phone], ["Origin", [l.origin_city, l.origin_country].filter(Boolean).join(", ")],
              ["Destination", [l.destination_city, l.destination_country].filter(Boolean).join(", ")], ["Parcel", l.parcel_type], ["Approx. weight", l.approx_weight_kg ? `${l.approx_weight_kg} kg` : null],
              ["Dimensions", l.dimensions_note], ["Preferred pickup", date(l.preferred_pickup_date)], ["Frequency", l.shipment_frequency], ["Source", l.source], ["Created", dateTime(l.created_at)],
              ["Lost reason", l.lost_reason], ["Notes", l.notes]]} />
          </Card>
          <Card title="Activity">
            {manage && <div className="mb-3 flex flex-col gap-2 sm:flex-row">
              <Select aria-label="Activity type" value={kind} onChange={(e) => setKind(e.target.value)} className="sm:w-32"><option value="call">Call</option><option value="email">Email</option><option value="meeting">Meeting</option><option value="note">Note</option></Select>
              <Input aria-label="Activity" placeholder="Summary of the conversation" value={note} onChange={(e) => setNote(e.target.value)} />
              <Button disabled={!note.trim()} onClick={async () => { await api(`/leads/${id}/activities`, { body: { kind, body: note } }); setNote(""); reload(); }}>Log</Button>
            </div>}
            {l.activities.length === 0 ? <EmptyState title="No activity yet" /> : (
              <ul className="divide-y divide-border">{l.activities.map((a) => <li key={a.id} className="flex gap-3 py-2.5 text-sm"><Avatar name={a.actor_name ?? "System"} size="sm" /><div className="min-w-0"><Badge>{a.kind.replace("_", " ")}</Badge> {a.body}<div className="text-xs text-muted">{a.actor_name ?? "System"} · {dateTime(a.occurred_at)}</div></div></li>)}</ul>
            )}
          </Card>
        </div>
        <div className="grid content-start gap-4">
          {manage && <Pipeline l={l} onSave={patch} />}
          {!l.customer_id && l.possible_duplicates.length > 0 && (
            <Card title="Matching customers">
              <ul className="grid gap-2 text-sm">{l.possible_duplicates.map((d) => (
                <li key={d.id} className="flex items-center justify-between gap-2"><Link className="text-brand hover:underline" href={`/app/customers/${d.id}`}>{d.code} {d.display_name}</Link>
                  {manage && <Button size="sm" variant="secondary" onClick={() => convert(d.id)}>Link</Button>}</li>))}</ul>
            </Card>
          )}
        </div>
      </div>
      <Dialog open={convertOpen} onClose={() => setConvertOpen(false)} title="Convert enquiry" footer={<><Button variant="secondary" onClick={() => setConvertOpen(false)}>Cancel</Button>
        <Button onClick={() => convert(undefined, false)}>Create customer</Button></>}>
        <p className="text-sm text-muted">A new customer account will be created from this enquiry's contact details. If a similar customer already exists the system will stop and show it, so you can link instead of creating a duplicate.</p>
      </Dialog>
    </>
  );
}

function Pipeline({ l, onSave }: { l: Lead; onSave: (b: object) => Promise<void> }) {
  const [status, setStatus] = useState(l.status);
  const [lost, setLost] = useState(l.lost_reason ?? "");
  const [fu, setFu] = useState(l.follow_up_date ?? "");
  const [owner, setOwner] = useState(l.assigned_to_id ?? "");
  return (
    <Card title="Pipeline">
      <div className="grid gap-3">
        <Field label="Status"><Select value={status} onChange={(e) => setStatus(e.target.value)}>{LEAD_STATUSES.filter((s) => s !== "converted" || l.status === "converted").map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}</Select></Field>
        {status === "lost" && <Field label="Lost reason" required><Input value={lost} onChange={(e) => setLost(e.target.value)} /></Field>}
        <Field label="Follow-up date"><Input type="date" value={fu} onChange={(e) => setFu(e.target.value)} /></Field>
        <Field label="Assigned to"><UserSelect permission="leads.manage" value={owner} onChange={setOwner} /></Field>
        <Button onClick={() => onSave({ status, lost_reason: status === "lost" ? lost : undefined, follow_up_date: fu || null, assigned_to_id: owner || null })}>Save</Button>
      </div>
    </Card>
  );
}

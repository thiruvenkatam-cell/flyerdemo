"use client";

import Link from "next/link";
import { useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { UserSelect } from "@/components/pickers";
import { Alert, Badge, Button, Card, Dialog, EmptyState, ErrorBox, Field, Input, PageHeader, Select, Spinner, StatusBadge, useToast } from "@/components/ui";
import { api, Page } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { date, todayISO } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type P = { id: string; reference: string; shipment_id: string; shipment_reference: string; scheduled_date: string; window_start: string | null; window_end: string | null; address: { line1: string; city: string; country_code: string };
  contact_name: string | null; contact_phone: string | null; assigned_user_id: string | null; assigned_user_name: string | null; package_count: number; expected_weight_kg: string | null; instructions: string | null;
  status: string; failure_reason: string | null; version: number };

export default function Pickups() {
  const { can } = useStaff();
  const toast = useToast();
  const [day, setDay] = useState(todayISO());
  const [range, setRange] = useState<"day" | "week">("day");
  const [status, setStatus] = useState("");
  const url = `/pickups?page_size=200&${range === "day" ? `on=${day}` : `date_from=${day}&date_to=${new Date(new Date(day).getTime() + 6 * 86400000).toISOString().slice(0, 10)}`}${status ? `&status=${status}` : ""}`;
  const { data, error, loading, reload } = useApi<Page<P>>(url);
  const [sel, setSel] = useState<P | null>(null);
  const [resched, setResched] = useState<P | null>(null);
  const [form, setForm] = useState({ assigned_user_id: "", status: "", failure_reason: "", collected_package_count: "" });
  const [rs, setRs] = useState({ scheduled_date: todayISO(1), reason: "" });
  const [err, setErr] = useState<string | null>(null);
  const manage = can("pickups.manage");

  const open = (p: P) => { setSel(p); setErr(null); setForm({ assigned_user_id: p.assigned_user_id ?? "", status: "", failure_reason: "", collected_package_count: String(p.package_count) }); };
  const save = async () => {
    if (!sel) return;
    setErr(null);
    const body: Record<string, unknown> = { version: sel.version };
    if (manage && form.assigned_user_id !== (sel.assigned_user_id ?? "")) body.assigned_user_id = form.assigned_user_id || null;
    if (form.status) body.status = form.status;
    if (form.status === "failed") body.failure_reason = form.failure_reason;
    if (form.status === "collected") body.collected_package_count = Number(form.collected_package_count);
    try { await api(`/pickups/${sel.id}`, { method: "PATCH", body }); toast("success", "Pickup updated"); setSel(null); reload(); } catch (e) { setErr(apiErrors(e).general); }
  };

  return (
    <>
      <PageHeader title="Pickup Management" crumbs={[{ label: "Operations" }, { label: "Pickups" }]} subtitle="Schedule pickups from a shipment's “Pickup & delivery” tab." />
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <Field label="Date"><Input type="date" value={day} onChange={(e) => setDay(e.target.value)} /></Field>
        <Field label="View"><Select value={range} onChange={(e) => setRange(e.target.value as "day" | "week")}><option value="day">Day</option><option value="week">7 days</option></Select></Field>
        <Field label="Status"><Select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All</option>{["scheduled", "assigned", "en_route", "collected", "failed", "rescheduled", "cancelled"].map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</Select></Field>
      </div>
      {error ? <ErrorBox error={error} /> : loading || !data ? <Spinner /> : data.items.length === 0 ? <Card><EmptyState title="No pickups in this period" /></Card> : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {data.items.map((p) => (
            <Card key={p.id} title={<span>{p.reference} <span className="font-normal text-muted">· {date(p.scheduled_date)}</span></span>} actions={<StatusBadge status={p.status} />}>
              <div className="grid gap-1 text-sm">
                <Link className="text-brand hover:underline" href={`/app/shipments/${p.shipment_id}`}>{p.shipment_reference}</Link>
                <p>{p.address.line1}, {p.address.city} {p.address.country_code}</p>
                <p className="text-muted">{p.contact_name} {p.contact_phone}</p>
                <p className="tabular">{p.window_start ? `${p.window_start.slice(0, 5)}–${p.window_end?.slice(0, 5) ?? ""}` : "Any time"} · {p.package_count} pcs{p.expected_weight_kg ? ` · ${p.expected_weight_kg} kg` : ""}</p>
                <p>{p.assigned_user_name ? <>Assigned to <b>{p.assigned_user_name}</b></> : <Badge tone="warning">Unassigned</Badge>}</p>
                {p.instructions && <p className="text-xs text-muted">{p.instructions}</p>}
                {p.failure_reason && <p className="text-xs text-danger">Failed: {p.failure_reason}</p>}
              </div>
              {manage && !["collected", "cancelled", "rescheduled"].includes(p.status) && <div className="mt-3 flex gap-2"><Button size="sm" onClick={() => open(p)}>Update</Button><Button size="sm" variant="secondary" onClick={() => { setResched(p); setErr(null); }}>Reschedule</Button></div>}
            </Card>
          ))}
        </div>
      )}
      <Dialog open={!!sel} onClose={() => setSel(null)} title={`Update ${sel?.reference ?? ""}`} footer={<><Button variant="secondary" onClick={() => setSel(null)}>Cancel</Button><Button onClick={save}>Save</Button></>}>
        <div className="grid gap-3">
          {err && <Alert tone="danger">{err}</Alert>}
          {manage && <Field label="Assigned to"><UserSelect permission="tasks.field" value={form.assigned_user_id} onChange={(x) => setForm({ ...form, assigned_user_id: x })} /></Field>}
          <Field label="Change status"><Select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}><option value="">No change</option><option value="en_route">En route</option><option value="collected">Collected</option><option value="failed">Failed</option><option value="cancelled">Cancelled</option></Select></Field>
          {form.status === "failed" && <Field label="Failure reason" required><Input value={form.failure_reason} onChange={(e) => setForm({ ...form, failure_reason: e.target.value })} /></Field>}
          {form.status === "collected" && <Field label="Pieces collected"><Input inputMode="numeric" value={form.collected_package_count} onChange={(e) => setForm({ ...form, collected_package_count: e.target.value })} /></Field>}
        </div>
      </Dialog>
      <Dialog open={!!resched} onClose={() => setResched(null)} title={`Reschedule ${resched?.reference ?? ""}`} footer={<><Button variant="secondary" onClick={() => setResched(null)}>Cancel</Button>
        <Button onClick={async () => { setErr(null); try { await api(`/pickups/${resched!.id}/reschedule`, { body: rs }); toast("success", "Pickup rescheduled"); setResched(null); reload(); } catch (e) { setErr(apiErrors(e).general); } }}>Reschedule</Button></>}>
        <div className="grid gap-3">{err && <Alert tone="danger">{err}</Alert>}
          <Field label="New date"><Input type="date" min={todayISO()} value={rs.scheduled_date} onChange={(e) => setRs({ ...rs, scheduled_date: e.target.value })} /></Field>
          <Field label="Reason" required><Input value={rs.reason} onChange={(e) => setRs({ ...rs, reason: e.target.value })} /></Field></div>
      </Dialog>
    </>
  );
}

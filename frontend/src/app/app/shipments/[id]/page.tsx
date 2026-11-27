"use client";

import Link from "next/link";
import { use, useState } from "react";
import { DocumentsPanel } from "@/components/documents-panel";
import { ShipmentProgress } from "@/components/shipment-progress";
import { apiErrors } from "@/components/form-helpers";
import { CurrencySelect, UserSelect } from "@/components/pickers";
import { Alert, Badge, Button, Card, Checkbox, ConfirmDialog, Dialog, EmptyState, ErrorBox, Field, Input, KV, PageHeader, Select, Spinner, StatusBadge, Tabs, Textarea, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { CUSTOMS_STATUSES, DELIVERY_RESULTS } from "@/lib/constants";
import { date, dateTime, humanize, money, todayISO } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useReference } from "@/lib/reference";

type Party = { name: string; company?: string | null; phone?: string | null; address: { line1: string; city: string; postal_code?: string | null; country_code: string } };
type Customs = { status: string; broker_name: string | null; broker_reference: string | null; estimated_duties: string | null; estimated_taxes: string | null; estimate_currency: string | null; estimate_source: string | null;
  estimate_recorded_at: string | null; assessed_duties: string | null; assessed_taxes: string | null; assessed_currency: string | null; assessment_source: string | null; assessed_at: string | null;
  duties_collected_by: string | null; hold_reason: string | null; cleared_at: string | null; notes: string | null; version: number };
type S = {
  id: string; reference: string; tracking_number: string; booking_id: string; customer: { id: string; code: string; name: string }; sender: Party; consignee: Party; origin_country: string; origin_city: string;
  destination_country: string; destination_city: string; service_name: string; shipping_term: { code: string; name: string; duties_payer: string; taxes_payer: string } | null;
  carrier: { id: string; name: string; adapter: string } | null; carrier_id: string | null; carrier_tracking_number: string | null; partner_reference: string | null; contents_description: string; declared_value: string; declared_currency: string;
  package_count: number; actual_weight_kg: string; chargeable_weight_kg: string | null; current_status: string; status_label: string; is_terminal: boolean; customs_status: string;
  estimated_delivery_from: string | null; estimated_delivery_to: string | null; actual_delivery_at: string | null; last_event_at: string | null; delivery_agent_id: string | null; delivery_agent_name: string | null;
  closed_at: string | null; internal_notes?: string | null; version: number; created_at: string;
  packages: { piece_number: number; length_cm: string; width_cm: string; height_cm: string; weight_kg: string; description: string | null; condition_note: string | null }[];
  pickups: { id: string; reference: string; scheduled_date: string; status: string; assigned_user_name: string | null; failure_reason: string | null }[];
  delivery_attempts: { id: string; attempted_at: string; result: string; recipient_name: string | null; failure_reason: string | null; notes: string | null; recorded_by_name: string | null }[];
  exceptions: { id: string; kind: string; severity: string; status: string; detail: string; detected_at: string; assigned_to_name: string | null }[];
  customs: Customs | null; claims: { id: string; reference: string; status: string }[] | null; tickets: { id: string; reference: string; subject: string; status: string }[] | null;
  invoices: { id: string; number: string | null; status: string; total: string; currency: string }[] | null;
  profitability: { revenue: Record<string, string>; costs: { currency: string; cost_type: string; amount: string; includes_estimates: boolean }[]; contribution_margin: { currency: string; amount: string } | null; missing_data: string[] } | null;
};
type Ev = { id: string; status_code: string | null; status_label: string | null; event_time: string; recorded_at: string; location: string | null; source: string; actor_name: string | null;
  customer_message: string | null; internal_note: string | null; customer_visible: boolean; external_event_id: string | null };

export default function ShipmentDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useStaff();
  const { data: s, error, loading, reload } = useApi<S>(`/shipments/${id}`);
  const [tab, setTab] = useState("overview");
  const toast = useToast();
  const [closeOpen, setCloseOpen] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  if (error) return <ErrorBox error={error} />;
  if (loading || !s) return <Spinner />;
  const openEx = s.exceptions.filter((e) => ["open", "in_progress"].includes(e.status));

  return (
    <>
      <PageHeader title={s.reference} subtitle={<>Tracking <b className="tabular">{s.tracking_number}</b> · <Link className="text-brand hover:underline" href={`/app/customers/${s.customer.id}`}>{s.customer.name}</Link> · {s.origin_city} → {s.destination_city}, {s.destination_country}</>}
        crumbs={[{ label: "Shipments", href: "/app/shipments" }, { label: s.reference }]}
        actions={<>
          <StatusBadge status={s.current_status} label={s.status_label} />
          {s.closed_at ? <Badge tone="neutral">Closed {date(s.closed_at)}</Badge> : s.is_terminal && can("shipments.manage") && <Button variant="secondary" onClick={() => setCloseOpen(true)}>Close shipment</Button>}
          <Link className="text-sm text-brand hover:underline" href={`/app/bookings/${s.booking_id}`}>Booking</Link>
        </>} />
      <div className="animate-in mb-5 rounded-2xl border border-border bg-surface px-4 py-5 shadow-card sm:px-8"><ShipmentProgress code={s.current_status} /></div>
      {err && <div className="mb-4"><Alert tone="danger">{err}</Alert></div>}
      {openEx.length > 0 && <div className="mb-4"><Alert tone="warning" title={`${openEx.length} open exception(s)`}>{openEx.map((e) => humanize(e.kind)).join(", ")} — <Link className="underline" href="/app/exceptions">open queue</Link></Alert></div>}
      <Tabs value={tab} onChange={setTab} tabs={[
        { id: "overview", label: "Overview" }, { id: "tracking", label: "Tracking timeline" }, { id: "packages", label: `Packages (${s.package_count})` },
        { id: "documents", label: "Documents" }, { id: "customs", label: "Customs", hidden: !can("customs.view") }, { id: "pickup", label: "Pickup & delivery" },
        { id: "finance", label: "Invoices & costs", hidden: !(can("invoices.view") || can("costs.view")) }, { id: "support", label: "Claims & support" }, { id: "audit", label: "Audit", hidden: !can("audit.view") },
      ]} />
      {tab === "overview" && <Overview s={s} reload={reload} />}
      {tab === "tracking" && <Timeline s={s} reload={reload} />}
      {tab === "packages" && (
        <Card bodyClassName="p-0"><table className="w-full text-sm"><thead><tr className="bg-surface-2 text-left text-xs text-muted"><th className="px-3 py-2">#</th><th className="px-3 py-2">Dimensions</th><th className="px-3 py-2">Weight</th><th className="px-3 py-2">Description</th><th className="px-3 py-2">Condition</th></tr></thead>
          <tbody>{s.packages.map((p) => <tr key={p.piece_number} className="border-t border-border"><td className="px-3 py-2">{p.piece_number}</td><td className="tabular px-3 py-2">{p.length_cm}×{p.width_cm}×{p.height_cm} cm</td>
            <td className="tabular px-3 py-2">{p.weight_kg} kg</td><td className="px-3 py-2">{p.description}</td><td className="px-3 py-2">{p.condition_note}</td></tr>)}</tbody></table></Card>
      )}
      {tab === "documents" && <div className="grid gap-4"><DocumentRequests id={id} /><DocumentsPanel scope={{ shipment_id: id }} /></div>}
      {tab === "customs" && <CustomsTab s={s} reload={reload} />}
      {tab === "pickup" && <PickupDelivery s={s} reload={reload} />}
      {tab === "finance" && <FinanceTab s={s} />}
      {tab === "support" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="Claims">{!s.claims ? <p className="text-sm text-muted">No access</p> : s.claims.length === 0 ? <EmptyState title="No claims" /> :
            <ul className="text-sm">{s.claims.map((c) => <li key={c.id} className="flex justify-between py-1"><Link className="text-brand hover:underline" href={`/app/claims/${c.id}`}>{c.reference}</Link><StatusBadge status={c.status} /></li>)}</ul>}</Card>
          <Card title="Support tickets">{!s.tickets ? <p className="text-sm text-muted">No access</p> : s.tickets.length === 0 ? <EmptyState title="No tickets" /> :
            <ul className="text-sm">{s.tickets.map((t) => <li key={t.id} className="flex justify-between py-1"><Link className="text-brand hover:underline" href={`/app/tickets/${t.id}`}>{t.reference} {t.subject}</Link><StatusBadge status={t.status} /></li>)}</ul>}</Card>
        </div>
      )}
      {tab === "audit" && <AuditTab id={id} />}
      <ConfirmDialog open={closeOpen} onClose={() => setCloseOpen(false)} title="Close shipment?" message="Closing marks the shipment's lifecycle complete. Open claims must be resolved first." confirmLabel="Close"
        onConfirm={async () => { try { await api(`/shipments/${id}/close`, { method: "POST" }); toast("success", "Shipment closed"); } catch (e) { setErr(apiErrors(e).general); } setCloseOpen(false); reload(); }} />
    </>
  );
}

function fmtParty(p: Party) {
  return <>{p.name}{p.company ? ` / ${p.company}` : ""}<br /><span className="text-muted">{p.address.line1}, {p.address.city} {p.address.postal_code ?? ""} {p.address.country_code}{p.phone ? ` · ${p.phone}` : ""}</span></>;
}

function Overview({ s, reload }: { s: S; reload: () => void }) {
  const { can } = useStaff();
  const { ref } = useReference();
  const toast = useToast();
  const [edit, setEdit] = useState(false);
  const [v, setV] = useState({ carrier_id: s.carrier_id ?? "", carrier_tracking_number: s.carrier_tracking_number ?? "", partner_reference: s.partner_reference ?? "",
    estimated_delivery_from: s.estimated_delivery_from ?? "", estimated_delivery_to: s.estimated_delivery_to ?? "", delivery_agent_id: s.delivery_agent_id ?? "", internal_notes: s.internal_notes ?? "" });
  const [err, setErr] = useState<string | null>(null);
  const save = async () => {
    setErr(null);
    const n = (x: string) => (x.trim() ? x.trim() : null);
    try {
      await api(`/shipments/${s.id}`, { method: "PATCH", body: { version: s.version, carrier_id: n(v.carrier_id), carrier_tracking_number: n(v.carrier_tracking_number), partner_reference: n(v.partner_reference),
        estimated_delivery_from: n(v.estimated_delivery_from), estimated_delivery_to: n(v.estimated_delivery_to), delivery_agent_id: n(v.delivery_agent_id), internal_notes: n(v.internal_notes) } });
      toast("success", "Shipment updated"); setEdit(false); reload();
    } catch (e) { setErr(apiErrors(e).general); }
  };
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Shipment"><KV items={[["Service", s.service_name], ["Shipping term", s.shipping_term ? `${s.shipping_term.code} — duties: ${s.shipping_term.duties_payer}, taxes: ${s.shipping_term.taxes_payer}` : "—"],
        ["Contents", s.contents_description], ["Declared value", money(s.declared_value, s.declared_currency)], ["Weight", `${s.actual_weight_kg} kg actual${s.chargeable_weight_kg ? ` · ${s.chargeable_weight_kg} kg chargeable` : ""}`],
        ["Estimated delivery", s.estimated_delivery_to ? `${date(s.estimated_delivery_from)} – ${date(s.estimated_delivery_to)} (estimate)` : "Not set"], ["Delivered", dateTime(s.actual_delivery_at)],
        ["Customs", <StatusBadge key="c" status={s.customs_status} />], ["Last event", dateTime(s.last_event_at)], ["Created", dateTime(s.created_at)]]} /></Card>
      <Card title="Parties"><KV cols={1} items={[["Sender", fmtParty(s.sender)], ["Consignee", fmtParty(s.consignee)]]} /></Card>
      <Card title="Carrier & assignment" actions={can("shipments.manage") && !edit && <Button size="sm" variant="secondary" onClick={() => setEdit(true)}>Edit</Button>}>
        {!edit ? <KV items={[["Carrier / partner", s.carrier ? `${s.carrier.name}${s.carrier.adapter === "manual" ? " (manual tracking)" : ""}` : "Not assigned"], ["Carrier tracking no.", s.carrier_tracking_number],
          ["Partner reference", s.partner_reference], ["Delivery agent", s.delivery_agent_name], ["Internal notes", s.internal_notes]]} /> : (
          <div className="grid gap-3 sm:grid-cols-2">
            {err && <div className="sm:col-span-2"><Alert tone="danger">{err}</Alert></div>}
            <Field label="Carrier / partner"><Select value={v.carrier_id} onChange={(e) => setV({ ...v, carrier_id: e.target.value })}><option value="">None</option>{ref?.carriers.filter((c) => c.is_active).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
            <Field label="Carrier tracking no."><Input value={v.carrier_tracking_number} onChange={(e) => setV({ ...v, carrier_tracking_number: e.target.value })} /></Field>
            <Field label="Partner reference"><Input value={v.partner_reference} onChange={(e) => setV({ ...v, partner_reference: e.target.value })} /></Field>
            <Field label="Delivery agent"><UserSelect permission="tasks.field" value={v.delivery_agent_id} onChange={(x) => setV({ ...v, delivery_agent_id: x })} /></Field>
            <Field label="ETA from"><Input type="date" value={v.estimated_delivery_from} onChange={(e) => setV({ ...v, estimated_delivery_from: e.target.value })} /></Field>
            <Field label="ETA to"><Input type="date" value={v.estimated_delivery_to} onChange={(e) => setV({ ...v, estimated_delivery_to: e.target.value })} /></Field>
            <Field label="Internal notes" className="sm:col-span-2"><Textarea value={v.internal_notes} onChange={(e) => setV({ ...v, internal_notes: e.target.value })} /></Field>
            <div className="flex gap-2 sm:col-span-2"><Button onClick={save}>Save</Button><Button variant="secondary" onClick={() => setEdit(false)}>Cancel</Button></div>
          </div>
        )}
      </Card>
      <Card title="Exceptions">{s.exceptions.length === 0 ? <EmptyState title="No exceptions" /> : (
        <ul className="divide-y divide-border text-sm">{s.exceptions.map((e) => <li key={e.id} className="py-2"><div className="flex items-center justify-between"><span className="font-medium">{humanize(e.kind)}</span><StatusBadge status={e.status} /></div>
          <div className="text-xs text-muted">{e.detail} · {dateTime(e.detected_at)}{e.assigned_to_name ? ` · ${e.assigned_to_name}` : ""}</div></li>)}</ul>
      )}</Card>
    </div>
  );
}

function Timeline({ s, reload }: { s: S; reload: () => void }) {
  const { can } = useStaff();
  const { ref } = useReference();
  const toast = useToast();
  const { data, reload: reloadEv } = useApi<Ev[]>(`/shipments/${s.id}/events`);
  const [v, setV] = useState({ status_code: "", event_time: "", location: "", customer_message: "", internal_note: "", customer_visible: true, force: false });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const add = async () => {
    setBusy(true); setErr(null);
    try {
      const r = await api<{ created: boolean }>(`/shipments/${s.id}/events`, { body: { status_code: v.status_code || null, event_time: v.event_time ? new Date(v.event_time).toISOString() : null,
        location: v.location || null, customer_message: v.customer_message || null, internal_note: v.internal_note || null, customer_visible: v.customer_visible, force: v.force } });
      toast(r.created ? "success" : "info", r.created ? "Event recorded" : "Duplicate event — already in history");
      setV({ ...v, status_code: "", event_time: "", customer_message: "", internal_note: "", force: false }); reloadEv(); reload();
    } catch (e) { setErr(apiErrors(e).general); } finally { setBusy(false); }
  };
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card title="History (newest first)" className="lg:col-span-2">
        {!data ? <Spinner /> : data.length === 0 ? <EmptyState title="No events" /> : (
          <ol className="relative ml-2 border-l border-border">{data.map((e) => (
            <li key={e.id} className="mb-4 ml-4">
              <span className={`absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full border-2 border-surface ${e.status_code ? "bg-brand" : "bg-muted"}`} aria-hidden />
              <div className="flex flex-wrap items-center gap-2 text-sm"><b>{e.status_label ?? "Note"}</b><Badge>{e.source}</Badge>{!e.customer_visible && <Badge tone="warning">Internal</Badge>}</div>
              <p className="text-xs text-muted">{dateTime(e.event_time)}{e.location ? ` · ${e.location}` : ""} · recorded {dateTime(e.recorded_at)} by {e.actor_name ?? e.source}{e.external_event_id ? ` · ext ${e.external_event_id}` : ""}</p>
              {e.customer_message && <p className="text-sm">{e.customer_message}</p>}
              {e.internal_note && <p className="text-sm text-muted">Internal: {e.internal_note}</p>}
            </li>
          ))}</ol>
        )}
      </Card>
      {can("shipments.update_status") && (
        <Card title="Record tracking event">
          <div className="grid gap-3">
            {err && <Alert tone="danger">{err}</Alert>}
            <Field label="Status" hint="Leave empty to add a note only. Deliveries are recorded under Pickup & delivery."><Select value={v.status_code} onChange={(e) => setV({ ...v, status_code: e.target.value })}>
              <option value="">— Note only —</option>{ref?.statuses.filter((x) => x.is_active && x.code !== "delivered").map((x) => <option key={x.code} value={x.code}>{x.label}</option>)}</Select></Field>
            <Field label="Event time" hint="Blank = now. Older events are kept in history but do not move the status backwards."><Input type="datetime-local" value={v.event_time} onChange={(e) => setV({ ...v, event_time: e.target.value })} /></Field>
            <Field label="Location (city, country)"><Input value={v.location} onChange={(e) => setV({ ...v, location: e.target.value })} /></Field>
            <Field label="Message for customer"><Input value={v.customer_message} onChange={(e) => setV({ ...v, customer_message: e.target.value })} /></Field>
            <Field label="Internal note"><Textarea value={v.internal_note} onChange={(e) => setV({ ...v, internal_note: e.target.value })} /></Field>
            <Checkbox label="Visible to customer" checked={v.customer_visible} onChange={(e) => setV({ ...v, customer_visible: e.target.checked })} />
            {s.is_terminal && can("shipments.manage") && <Checkbox label="Override final status (requires internal note)" checked={v.force} onChange={(e) => setV({ ...v, force: e.target.checked })} />}
            <Button onClick={add} loading={busy}>Record event</Button>
          </div>
        </Card>
      )}
    </div>
  );
}

function DocumentRequests({ id }: { id: string }) {
  const { can } = useStaff();
  const { ref } = useReference();
  const { data, reload } = useApi<{ checklist: { document_type_code: string; mandatory: boolean; status: string; notes: string | null }[]; requests: { id: string; document_type_code: string; status: string; message: string | null; due_date: string | null; created_at: string }[] }>(can("customs.view") ? `/shipments/${id}/customs` : null);
  const [type, setType] = useState("commercial_invoice");
  const [msg, setMsg] = useState("");
  const [due, setDue] = useState("");
  if (!can("customs.view")) return null;
  if (!data) return <Spinner />;
  const name = (c: string) => ref?.document_types.find((t) => t.code === c)?.name ?? c;
  return (
    <Card title="Required documents & requests">
      <div className="grid gap-4 lg:grid-cols-2">
        <div>
          <p className="mb-2 text-xs font-medium uppercase text-muted">Destination checklist</p>
          {data.checklist.length === 0 ? <p className="text-sm text-muted">No configured requirements for this destination.</p> : (
            <ul className="grid gap-1 text-sm">{data.checklist.map((c) => <li key={c.document_type_code} className="flex justify-between gap-2"><span>{name(c.document_type_code)} {!c.mandatory && <span className="text-xs text-muted">(if applicable)</span>}</span>
              <StatusBadge status={c.status === "missing" ? (c.mandatory ? "failed" : "pending") : c.status === "uploaded" ? "pending_approval" : "approved"} label={c.status} /></li>)}</ul>
          )}
        </div>
        <div>
          <p className="mb-2 text-xs font-medium uppercase text-muted">Requests to customer</p>
          <ul className="mb-3 grid gap-1 text-sm">{data.requests.map((r) => <li key={r.id} className="flex items-center justify-between gap-2"><span>{name(r.document_type_code)} {r.due_date && <span className="text-xs text-muted">due {date(r.due_date)}</span>}</span>
            <span className="flex items-center gap-1"><StatusBadge status={r.status} />{r.status === "open" && can("documents.review") && <Button size="sm" variant="ghost" onClick={async () => { await api(`/document-requests/${r.id}/cancel`, { method: "POST" }); reload(); }}>Cancel</Button>}</span></li>)}</ul>
          {can("documents.review") && <div className="grid gap-2">
            <Select aria-label="Document to request" value={type} onChange={(e) => setType(e.target.value)}>{ref?.document_types.filter((t) => t.customer_uploadable).map((t) => <option key={t.code} value={t.code}>{t.name}</option>)}</Select>
            <Input aria-label="Message" placeholder="Message to customer" value={msg} onChange={(e) => setMsg(e.target.value)} />
            <Input aria-label="Due date" type="date" value={due} onChange={(e) => setDue(e.target.value)} />
            <Button size="sm" onClick={async () => { await api(`/shipments/${id}/document-requests`, { body: { document_type_code: type, message: msg || null, due_date: due || null } }); setMsg(""); reload(); }}>Request from customer</Button>
          </div>}
        </div>
      </div>
    </Card>
  );
}

function CustomsTab({ s, reload }: { s: S; reload: () => void }) {
  const { can } = useStaff();
  const toast = useToast();
  const c = s.customs;
  const [v, setV] = useState({ status: c?.status ?? "documents_pending", broker_name: c?.broker_name ?? "", broker_reference: c?.broker_reference ?? "", estimated_duties: c?.estimated_duties ?? "",
    estimated_taxes: c?.estimated_taxes ?? "", estimate_currency: c?.estimate_currency ?? "LKR", estimate_source: c?.estimate_source ?? "", assessed_duties: c?.assessed_duties ?? "",
    assessed_taxes: c?.assessed_taxes ?? "", assessed_currency: c?.assessed_currency ?? "LKR", assessment_source: c?.assessment_source ?? "", duties_collected_by: c?.duties_collected_by ?? "", hold_reason: c?.hold_reason ?? "", notes: c?.notes ?? "" });
  const [err, setErr] = useState<string | null>(null);
  if (!c) return <EmptyState title="Customs not required">Domestic shipment — no customs record.</EmptyState>;
  const save = async () => {
    setErr(null);
    const n = (x: string) => (x.trim() ? x.trim() : null);
    const body: Record<string, unknown> = { version: c.version, status: v.status, broker_name: n(v.broker_name), broker_reference: n(v.broker_reference), duties_collected_by: n(v.duties_collected_by), hold_reason: n(v.hold_reason), notes: n(v.notes) };
    if (v.estimated_duties || v.estimated_taxes) Object.assign(body, { estimated_duties: n(v.estimated_duties), estimated_taxes: n(v.estimated_taxes), estimate_currency: v.estimate_currency, estimate_source: n(v.estimate_source) });
    if (v.assessed_duties || v.assessed_taxes) Object.assign(body, { assessed_duties: n(v.assessed_duties), assessed_taxes: n(v.assessed_taxes), assessed_currency: v.assessed_currency, assessment_source: n(v.assessment_source) });
    try { await api(`/shipments/${s.id}/customs`, { method: "PATCH", body }); toast("success", "Customs updated"); reload(); } catch (e) { setErr(apiErrors(e).general); }
  };
  const ro = !can("customs.manage");
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Customs workflow">
        <div className="grid gap-3 sm:grid-cols-2">
          {err && <div className="sm:col-span-2"><Alert tone="danger">{err}</Alert></div>}
          <Field label="Status"><Select disabled={ro} value={v.status} onChange={(e) => setV({ ...v, status: e.target.value })}>{CUSTOMS_STATUSES.map((x) => <option key={x} value={x}>{humanize(x)}</option>)}</Select></Field>
          <Field label="Duties collected by"><Select disabled={ro} value={v.duties_collected_by} onChange={(e) => setV({ ...v, duties_collected_by: e.target.value })}><option value="">Not set</option><option value="courier">Courier (re-billed)</option><option value="authority">Paid directly to authority</option><option value="partner">Destination partner</option><option value="consignee_direct">Consignee directly</option></Select></Field>
          <Field label="Broker"><Input disabled={ro} value={v.broker_name} onChange={(e) => setV({ ...v, broker_name: e.target.value })} /></Field>
          <Field label="Broker reference"><Input disabled={ro} value={v.broker_reference} onChange={(e) => setV({ ...v, broker_reference: e.target.value })} /></Field>
          {v.status === "hold" && <Field label="Hold reason" required className="sm:col-span-2"><Textarea disabled={ro} value={v.hold_reason} onChange={(e) => setV({ ...v, hold_reason: e.target.value })} /></Field>}
          <Field label="Notes" className="sm:col-span-2"><Textarea disabled={ro} value={v.notes} onChange={(e) => setV({ ...v, notes: e.target.value })} /></Field>
        </div>
        <p className="mt-3 text-xs text-muted">The system records customs progress; it cannot guarantee clearance. Responsibility: duties — {s.shipping_term?.duties_payer ?? "?"}, taxes — {s.shipping_term?.taxes_payer ?? "?"} ({s.shipping_term?.code ?? "no term"}).</p>
      </Card>
      <Card title="Duties & taxes">
        <p className="mb-2 text-xs font-medium uppercase text-warning">Estimate (not final)</p>
        <div className="grid gap-2 sm:grid-cols-3">
          <Field label="Duties"><Input disabled={ro} inputMode="decimal" value={v.estimated_duties} onChange={(e) => setV({ ...v, estimated_duties: e.target.value })} /></Field>
          <Field label="Taxes"><Input disabled={ro} inputMode="decimal" value={v.estimated_taxes} onChange={(e) => setV({ ...v, estimated_taxes: e.target.value })} /></Field>
          <Field label="Currency"><CurrencySelect value={v.estimate_currency} onChange={(x) => setV({ ...v, estimate_currency: x })} /></Field>
          <Field label="Source of estimate" className="sm:col-span-3"><Input disabled={ro} placeholder="e.g. broker email 12 Nov" value={v.estimate_source} onChange={(e) => setV({ ...v, estimate_source: e.target.value })} /></Field>
        </div>
        {c.estimate_recorded_at && <p className="text-xs text-muted">Recorded {dateTime(c.estimate_recorded_at)}</p>}
        <p className="mb-2 mt-4 text-xs font-medium uppercase text-success">Actual assessment</p>
        <div className="grid gap-2 sm:grid-cols-3">
          <Field label="Duties"><Input disabled={ro} inputMode="decimal" value={v.assessed_duties} onChange={(e) => setV({ ...v, assessed_duties: e.target.value })} /></Field>
          <Field label="Taxes"><Input disabled={ro} inputMode="decimal" value={v.assessed_taxes} onChange={(e) => setV({ ...v, assessed_taxes: e.target.value })} /></Field>
          <Field label="Currency"><CurrencySelect value={v.assessed_currency} onChange={(x) => setV({ ...v, assessed_currency: x })} /></Field>
          <Field label="Assessment source" className="sm:col-span-3"><Input disabled={ro} placeholder="e.g. customs notice no." value={v.assessment_source} onChange={(e) => setV({ ...v, assessment_source: e.target.value })} /></Field>
        </div>
        {!ro && <Button className="mt-4" onClick={save}>Save customs record</Button>}
      </Card>
    </div>
  );
}

function PickupDelivery({ s, reload }: { s: S; reload: () => void }) {
  const { can } = useStaff();
  const toast = useToast();
  const [pk, setPk] = useState({ scheduled_date: todayISO(1), window_start: "", window_end: "", assigned_user_id: "", instructions: "" });
  const [dv, setDv] = useState({ result: "delivered", recipient_name: "", failure_reason: "", notes: "", location: "", photo_document_id: "" });
  const [err, setErr] = useState<string | null>(null);
  const [podOpen, setPodOpen] = useState(false);
  const schedule = async () => {
    setErr(null);
    try { await api("/pickups", { body: { shipment_id: s.id, scheduled_date: pk.scheduled_date, window_start: pk.window_start || null, window_end: pk.window_end || null, assigned_user_id: pk.assigned_user_id || null, instructions: pk.instructions || null } }); toast("success", "Pickup scheduled"); reload(); }
    catch (e) { setErr(apiErrors(e).general); }
  };
  const deliver = async () => {
    setErr(null);
    try { await api(`/shipments/${s.id}/delivery-attempts`, { body: { result: dv.result, recipient_name: dv.recipient_name || null, failure_reason: dv.failure_reason || null, notes: dv.notes || null, location: dv.location || null, photo_document_id: dv.photo_document_id || null } });
      toast("success", "Delivery recorded"); setPodOpen(false); reload(); }
    catch (e) { setErr(apiErrors(e).general); }
  };
  const activePickup = s.pickups.some((p) => ["requested", "scheduled", "assigned", "en_route"].includes(p.status));
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {err && <div className="lg:col-span-2"><Alert tone="danger">{err}</Alert></div>}
      <Card title="Pickups">
        {s.pickups.length === 0 ? <EmptyState title="No pickup scheduled" /> : <ul className="mb-3 divide-y divide-border text-sm">{s.pickups.map((p) => <li key={p.id} className="flex justify-between py-2">
          <span><b>{p.reference}</b> · {date(p.scheduled_date)} · {p.assigned_user_name ?? "unassigned"}{p.failure_reason ? ` · ${p.failure_reason}` : ""}</span><StatusBadge status={p.status} /></li>)}</ul>}
        {can("pickups.manage") && !activePickup && ["booking_confirmed", "pickup_scheduled"].includes(s.current_status) && (
          <div className="grid gap-2 border-t border-border pt-3 sm:grid-cols-3">
            <Field label="Date"><Input type="date" min={todayISO()} value={pk.scheduled_date} onChange={(e) => setPk({ ...pk, scheduled_date: e.target.value })} /></Field>
            <Field label="From"><Input type="time" value={pk.window_start} onChange={(e) => setPk({ ...pk, window_start: e.target.value })} /></Field>
            <Field label="To"><Input type="time" value={pk.window_end} onChange={(e) => setPk({ ...pk, window_end: e.target.value })} /></Field>
            <Field label="Assign to" className="sm:col-span-3"><UserSelect permission="tasks.field" value={pk.assigned_user_id} onChange={(x) => setPk({ ...pk, assigned_user_id: x })} /></Field>
            <Field label="Instructions" className="sm:col-span-3"><Input value={pk.instructions} onChange={(e) => setPk({ ...pk, instructions: e.target.value })} /></Field>
            <Button onClick={schedule} className="sm:col-span-3">Schedule pickup</Button>
          </div>
        )}
      </Card>
      <Card title="Delivery attempts & proof of delivery" actions={can("delivery.manage") && !s.is_terminal && <Button size="sm" onClick={() => setPodOpen(true)}>Record attempt</Button>}>
        {s.delivery_attempts.length === 0 ? <EmptyState title="No delivery attempts" /> : <ul className="divide-y divide-border text-sm">{s.delivery_attempts.map((d) => <li key={d.id} className="py-2">
          <div className="flex justify-between"><span>{dateTime(d.attempted_at)}</span><StatusBadge status={d.result === "delivered" ? "delivered" : "failed"} label={humanize(d.result)} /></div>
          <div className="text-xs text-muted">{d.recipient_name ? `Received by ${d.recipient_name}` : d.failure_reason} · recorded by {d.recorded_by_name}{d.notes ? ` · ${d.notes}` : ""}</div></li>)}</ul>}
      </Card>
      <Dialog open={podOpen} onClose={() => setPodOpen(false)} title="Record delivery attempt" wide footer={<><Button variant="secondary" onClick={() => setPodOpen(false)}>Cancel</Button><Button onClick={deliver}>Save</Button></>}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Result"><Select value={dv.result} onChange={(e) => setDv({ ...dv, result: e.target.value })}>{DELIVERY_RESULTS.map((r) => <option key={r} value={r}>{humanize(r)}</option>)}</Select></Field>
          {dv.result === "delivered" ? <Field label="Recipient name" required><Input value={dv.recipient_name} onChange={(e) => setDv({ ...dv, recipient_name: e.target.value })} /></Field>
            : <Field label="Failure reason" required><Input value={dv.failure_reason} onChange={(e) => setDv({ ...dv, failure_reason: e.target.value })} /></Field>}
          <Field label="Location"><Input value={dv.location} onChange={(e) => setDv({ ...dv, location: e.target.value })} /></Field>
          <Field label="Notes"><Input value={dv.notes} onChange={(e) => setDv({ ...dv, notes: e.target.value })} /></Field>
        </div>
        <div className="mt-4"><DocumentsPanel title="Upload POD photo / signature (then it is linked automatically)" scope={{ shipment_id: s.id }} onUploaded={(d) => setDv((x) => ({ ...x, photo_document_id: d.id }))} /></div>
        {dv.photo_document_id && <p className="mt-2 text-xs text-success">Evidence document attached.</p>}
      </Dialog>
    </div>
  );
}

function FinanceTab({ s }: { s: S }) {
  const { can } = useStaff();
  const toast = useToast();
  const { data, reload } = useApi<{ costs: { id: string; cost_type: string; amount: string; currency: string; incurred_on: string; is_estimate: boolean; vendor_reference: string | null; notes: string | null }[] }>(can("costs.view") ? `/shipments/${s.id}/costs` : null);
  const [c, setC] = useState({ cost_type: "carrier", amount: "", currency: "INR", incurred_on: todayISO(), is_estimate: false, vendor_reference: "", notes: "" });
  const [err, setErr] = useState<string | null>(null);
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {s.invoices && <Card title="Invoices">{s.invoices.length === 0 ? <EmptyState title="Not invoiced yet" action={can("invoices.manage") ? <Link className="text-sm text-brand hover:underline" href={`/app/invoices/new?customer=${s.customer.id}&shipment=${s.id}`}>Create invoice</Link> : undefined} /> :
        <ul className="text-sm">{s.invoices.map((i) => <li key={i.id} className="flex justify-between py-1"><Link className="text-brand hover:underline" href={`/app/invoices/${i.id}`}>{i.number ?? "Draft"}</Link><span className="tabular">{money(i.total, i.currency)}</span><StatusBadge status={i.status} /></li>)}</ul>}</Card>}
      {s.profitability && <Card title="Contribution margin">
        <KV items={[["Revenue (issued invoices)", Object.entries(s.profitability.revenue).map(([k, v]) => money(v, k)).join(", ") || "—"],
          ["Margin", s.profitability.contribution_margin ? money(s.profitability.contribution_margin.amount, s.profitability.contribution_margin.currency) : "Not calculable"]]} />
        {s.profitability.missing_data.length > 0 && <p className="mt-2 text-xs text-warning">Missing data: {s.profitability.missing_data.join("; ")}. Missing costs are not treated as zero.</p>}
      </Card>}
      {can("costs.view") && <Card title="Recorded direct costs" className="lg:col-span-2" bodyClassName="p-0">
        {!data ? <Spinner /> : data.costs.length === 0 ? <EmptyState title="No costs recorded" /> : (
          <table className="w-full text-sm"><tbody>{data.costs.map((x) => <tr key={x.id} className="border-t border-border first:border-0"><td className="px-3 py-2">{humanize(x.cost_type)} {x.is_estimate && <Badge tone="warning">estimate</Badge>}</td>
            <td className="tabular px-3 py-2">{money(x.amount, x.currency)}</td><td className="px-3 py-2">{date(x.incurred_on)}</td><td className="px-3 py-2 text-muted">{x.vendor_reference} {x.notes}</td>
            <td className="px-3 py-2 text-right">{can("costs.manage") && <Button size="sm" variant="ghost" onClick={async () => { await api(`/shipments/${s.id}/costs/${x.id}`, { method: "DELETE" }); reload(); }}>Remove</Button>}</td></tr>)}</tbody></table>
        )}
        {can("costs.manage") && <div className="grid gap-2 border-t border-border p-3 sm:grid-cols-4">
          {err && <div className="sm:col-span-4"><Alert tone="danger">{err}</Alert></div>}
          <Select aria-label="Cost type" value={c.cost_type} onChange={(e) => setC({ ...c, cost_type: e.target.value })}>{["carrier", "pickup", "partner", "handling", "surcharge", "refund", "other"].map((t) => <option key={t} value={t}>{humanize(t)}</option>)}</Select>
          <Input aria-label="Amount" inputMode="decimal" placeholder="Amount" value={c.amount} onChange={(e) => setC({ ...c, amount: e.target.value })} />
          <CurrencySelect value={c.currency} onChange={(x) => setC({ ...c, currency: x })} />
          <Input aria-label="Incurred on" type="date" value={c.incurred_on} onChange={(e) => setC({ ...c, incurred_on: e.target.value })} />
          <Input aria-label="Vendor reference" placeholder="Vendor bill / ref" value={c.vendor_reference} onChange={(e) => setC({ ...c, vendor_reference: e.target.value })} />
          <Input aria-label="Notes" placeholder="Notes" className="sm:col-span-2" value={c.notes} onChange={(e) => setC({ ...c, notes: e.target.value })} />
          <Checkbox label="Estimate" checked={c.is_estimate} onChange={(e) => setC({ ...c, is_estimate: e.target.checked })} />
          <Button size="sm" className="sm:col-span-4" disabled={!c.amount} onClick={async () => {
            setErr(null);
            try { await api(`/shipments/${s.id}/costs`, { body: { ...c, vendor_reference: c.vendor_reference || null, notes: c.notes || null } }); toast("success", "Cost recorded"); setC({ ...c, amount: "", vendor_reference: "", notes: "" }); reload(); }
            catch (e) { setErr(apiErrors(e).general); }
          }}>Record cost</Button>
        </div>}
      </Card>}
    </div>
  );
}

function AuditTab({ id }: { id: string }) {
  const { data } = useApi<{ at: string; actor: string; action: string; summary: string; before: object | null; after: object | null }[]>(`/shipments/${id}/audit`);
  if (!data) return <Spinner />;
  return (
    <Card bodyClassName="p-0">{data.length === 0 ? <EmptyState title="No audit entries" /> : (
      <ul className="divide-y divide-border">{data.map((a, i) => <li key={i} className="px-3 py-2 text-sm"><div className="flex justify-between gap-2"><span>{a.summary}</span><span className="text-xs text-muted">{dateTime(a.at)}</span></div>
        <div className="text-xs text-muted">{a.actor} · {a.action}</div>
        {(a.before || a.after) && <details className="mt-1 text-xs"><summary className="cursor-pointer text-brand">Changes</summary><pre className="mt-1 overflow-x-auto rounded bg-surface-2 p-2">{JSON.stringify({ before: a.before, after: a.after }, null, 2)}</pre></details>}</li>)}</ul>
    )}</Card>
  );
}

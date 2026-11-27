"use client";

import Link from "next/link";
import { use, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { CountrySelect } from "@/components/pickers";
import { Alert, Avatar, Badge, Button, Card, Checkbox, ConfirmDialog, Dialog, EmptyState, ErrorBox, Field, Input, KV, LinkButton, PageHeader, Person, Select, Spinner, StatusBadge, Tabs, Textarea, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { date, dateTime, humanize, money, moneyMap } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type Customer = {
  id: string; code: string; customer_type: string; display_name: string; legal_name: string | null; primary_contact_name: string | null; email: string | null; phone: string | null;
  country_code: string | null; preferred_currency: string; status: string; category: string | null; account_owner_name: string | null; email_opt_in: boolean; sms_opt_in: boolean;
  archived_at: string | null; version: number; created_at: string; tax_id?: string | null; credit_terms_days?: number; credit_limit?: string | null; credit_hold?: boolean; credit_hold_reason?: string | null;
  internal_notes?: string | null; billing_cycle?: string;
  contacts: { id: string; name: string; email: string | null; phone: string | null; role: string | null; is_billing: boolean }[];
  addresses: { id: string; kind: string; label: string | null; line1: string; line2: string | null; city: string; postal_code: string | null; country_code: string; is_default: boolean }[];
  counts: { shipments: number; open_quotations: number; open_tickets: number; open_claims: number };
  outstanding?: { by_currency: Record<string, string>; overdue_by_currency: Record<string, string>; open_invoices: number };
};

export default function CustomerDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useStaff();
  const toast = useToast();
  const { data: c, error, loading, reload } = useApi<Customer>(`/customers/${id}`);
  const [tab, setTab] = useState("overview");
  const [editing, setEditing] = useState(false);
  const [archiveOpen, setArchiveOpen] = useState(false);

  if (error) return <ErrorBox error={error} />;
  if (loading || !c) return <Spinner />;
  const manage = can("customers.manage");

  const archive = async () => {
    await api(`/customers/${id}/${c.archived_at ? "restore" : "archive"}`, { method: "POST" });
    toast("success", c.archived_at ? "Customer restored" : "Customer archived");
    setArchiveOpen(false); reload();
  };

  return (
    <>
      <PageHeader title={c.display_name} subtitle={<>{c.code} · <span className="capitalize">{c.customer_type}</span>{c.archived_at && <Badge tone="danger" className="ml-2">Archived</Badge>}</>}
        crumbs={[{ label: "Customers", href: "/app/customers" }, { label: c.code }]}
        actions={<>
          {can("quotations.manage") && <LinkButton variant="secondary" href={`/app/quotations/new?customer=${c.id}`}>New quotation</LinkButton>}
          {can("bookings.manage") && <LinkButton variant="secondary" href={`/app/bookings/new?customer=${c.id}`}>New booking</LinkButton>}
          {(manage || can("credit.manage")) && <Button onClick={() => setEditing(true)}>Edit</Button>}
          {manage && <Button variant="ghost" onClick={() => setArchiveOpen(true)}>{c.archived_at ? "Restore" : "Archive"}</Button>}
        </>} />
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-5">
        <Card><div className="text-xs text-muted">Shipments</div><div className="tabular text-xl font-semibold">{c.counts.shipments}</div></Card>
        <Card><div className="text-xs text-muted">Open quotations</div><div className="tabular text-xl font-semibold">{c.counts.open_quotations}</div></Card>
        <Card><div className="text-xs text-muted">Open tickets</div><div className="tabular text-xl font-semibold">{c.counts.open_tickets}</div></Card>
        <Card><div className="text-xs text-muted">Open claims</div><div className="tabular text-xl font-semibold">{c.counts.open_claims}</div></Card>
        {c.outstanding && <Card><div className="text-xs text-muted">Outstanding</div><div className="tabular text-sm font-semibold">{moneyMap(c.outstanding.by_currency)}</div>
          {Object.keys(c.outstanding.overdue_by_currency).length > 0 && <div className="text-xs text-danger">Overdue {moneyMap(c.outstanding.overdue_by_currency)}</div>}</Card>}
      </div>
      {c.credit_hold && <div className="mb-4"><Alert tone="danger" title="Credit hold">{c.credit_hold_reason || "No reason recorded"}</Alert></div>}
      <Tabs value={tab} onChange={setTab} tabs={[
        { id: "overview", label: "Overview" }, { id: "contacts", label: "Contacts & addresses" }, { id: "activity", label: "Activity" },
        { id: "history", label: "Shipments & records" }, { id: "portal", label: "Portal access" }, { id: "statement", label: "Statement", hidden: !can("invoices.view") },
      ]} />
      {tab === "overview" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="Account"><KV items={[["Legal name", c.legal_name], ["Primary contact", c.primary_contact_name], ["Email", c.email], ["Phone", c.phone], ["Country", c.country_code],
            ["Preferred currency", c.preferred_currency], ["Status", <StatusBadge key="s" status={c.status} />], ["Category", c.category], ["Account owner", <Person key="o" name={c.account_owner_name} />],
            ["Notifications", c.email_opt_in ? "Email allowed" : "Opted out"], ["Customer since", date(c.created_at)]]} /></Card>
          {"tax_id" in c && <Card title="Restricted"><KV items={[["Tax ID", c.tax_id], ["Credit terms", `${c.credit_terms_days ?? 0} days`], ["Credit limit", c.credit_limit ? money(c.credit_limit, c.preferred_currency) : "None"],
            ["Billing cycle", humanize(c.billing_cycle)], ["Credit hold", c.credit_hold ? "Yes" : "No"], ["Internal notes", c.internal_notes]]} /></Card>}
        </div>
      )}
      {tab === "contacts" && <Contacts c={c} manage={manage} reload={reload} />}
      {tab === "activity" && <Activities id={id} manage={manage} />}
      {tab === "history" && <History id={id} />}
      {tab === "portal" && <PortalAccess id={id} />}
      {tab === "statement" && <Statement id={id} />}
      {editing && <EditDialog c={c} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); reload(); }} />}
      <ConfirmDialog open={archiveOpen} onClose={() => setArchiveOpen(false)} onConfirm={archive} title={c.archived_at ? "Restore customer?" : "Archive customer?"}
        message={c.archived_at ? "The customer will appear in lists again." : "Archived customers are hidden from lists and cannot receive new quotations or bookings. History is kept."} danger={!c.archived_at} confirmLabel={c.archived_at ? "Restore" : "Archive"} />
    </>
  );
}

function EditDialog({ c, onClose, onSaved }: { c: Customer; onClose: () => void; onSaved: () => void }) {
  const { can } = useStaff();
  const manage = can("customers.manage");
  const [v, setV] = useState({ display_name: c.display_name, legal_name: c.legal_name ?? "", primary_contact_name: c.primary_contact_name ?? "", email: c.email ?? "", phone: c.phone ?? "",
    status: c.status, category: c.category ?? "", email_opt_in: c.email_opt_in, country_code: c.country_code ?? "", tax_id: c.tax_id ?? "", internal_notes: c.internal_notes ?? "",
    credit_terms_days: String(c.credit_terms_days ?? 0), credit_limit: c.credit_limit ?? "", credit_hold: !!c.credit_hold, credit_hold_reason: c.credit_hold_reason ?? "" });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true); setErr(null);
    const n = (s: string) => (s.trim() ? s.trim() : null);
    const body: Record<string, unknown> = { version: c.version };
    if (manage) Object.assign(body, { display_name: v.display_name, legal_name: n(v.legal_name), primary_contact_name: n(v.primary_contact_name), email: n(v.email), phone: n(v.phone),
      status: v.status, category: n(v.category), email_opt_in: v.email_opt_in, country_code: n(v.country_code) });
    if (manage && can("customers.view_sensitive")) Object.assign(body, { tax_id: n(v.tax_id), internal_notes: n(v.internal_notes) });
    if (can("credit.manage")) Object.assign(body, { credit_terms_days: Number(v.credit_terms_days) || 0, credit_limit: n(v.credit_limit), credit_hold: v.credit_hold, credit_hold_reason: n(v.credit_hold_reason) });
    try { await api(`/customers/${c.id}`, { method: "PATCH", body }); onSaved(); } catch (e) { setErr(apiErrors(e).general); } finally { setBusy(false); }
  };
  return (
    <Dialog open onClose={onClose} title={`Edit ${c.code}`} wide footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save} loading={busy}>Save changes</Button></>}>
      {err && <div className="mb-3"><Alert tone="danger">{err}</Alert></div>}
      {manage && <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Display name" required><Input value={v.display_name} onChange={(e) => setV({ ...v, display_name: e.target.value })} /></Field>
        <Field label="Legal name"><Input value={v.legal_name} onChange={(e) => setV({ ...v, legal_name: e.target.value })} /></Field>
        <Field label="Primary contact"><Input value={v.primary_contact_name} onChange={(e) => setV({ ...v, primary_contact_name: e.target.value })} /></Field>
        <Field label="Email"><Input value={v.email} onChange={(e) => setV({ ...v, email: e.target.value })} /></Field>
        <Field label="Phone"><Input value={v.phone} onChange={(e) => setV({ ...v, phone: e.target.value })} /></Field>
        <Field label="Country"><CountrySelect value={v.country_code} onChange={(x) => setV({ ...v, country_code: x })} /></Field>
        <Field label="Status"><Select value={v.status} onChange={(e) => setV({ ...v, status: e.target.value })}>{["prospect", "active", "on_hold", "inactive"].map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</Select></Field>
        <Field label="Category"><Input value={v.category} onChange={(e) => setV({ ...v, category: e.target.value })} /></Field>
        <Checkbox label="Email notifications allowed" checked={v.email_opt_in} onChange={(e) => setV({ ...v, email_opt_in: e.target.checked })} />
        {can("customers.view_sensitive") && <>
          <Field label="Tax ID"><Input value={v.tax_id} onChange={(e) => setV({ ...v, tax_id: e.target.value })} /></Field>
          <Field label="Internal notes" className="sm:col-span-2"><Textarea value={v.internal_notes} onChange={(e) => setV({ ...v, internal_notes: e.target.value })} /></Field>
        </>}
      </div>}
      {can("credit.manage") && <div className="mt-4 grid gap-3 border-t border-border pt-4 sm:grid-cols-2">
        <Field label="Credit terms (days)"><Input inputMode="numeric" value={v.credit_terms_days} onChange={(e) => setV({ ...v, credit_terms_days: e.target.value })} /></Field>
        <Field label="Credit limit" hint="Blank = no limit"><Input inputMode="decimal" value={v.credit_limit} onChange={(e) => setV({ ...v, credit_limit: e.target.value })} /></Field>
        <Checkbox label="Credit hold" checked={v.credit_hold} onChange={(e) => setV({ ...v, credit_hold: e.target.checked })} />
        <Field label="Hold reason"><Input value={v.credit_hold_reason} onChange={(e) => setV({ ...v, credit_hold_reason: e.target.value })} /></Field>
      </div>}
    </Dialog>
  );
}

function Contacts({ c, manage, reload }: { c: Customer; manage: boolean; reload: () => void }) {
  const toast = useToast();
  const [contact, setContact] = useState({ name: "", email: "", phone: "", role: "", is_billing: false });
  const [addr, setAddr] = useState({ kind: "pickup", label: "", line1: "", city: "", postal_code: "", country_code: c.country_code || "IN", is_default: false });
  const [err, setErr] = useState<string | null>(null);
  const n = (s: string) => (s.trim() ? s.trim() : null);
  const add = async (path: string, body: object) => {
    setErr(null);
    try { await api(`/customers/${c.id}/${path}`, { body }); toast("success", "Saved"); reload(); } catch (e) { setErr(apiErrors(e).general); }
  };
  const remove = async (path: string) => { await api(`/customers/${c.id}/${path}`, { method: "DELETE" }); reload(); };
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {err && <div className="lg:col-span-2"><Alert tone="danger">{err}</Alert></div>}
      <Card title="Contacts">
        {c.contacts.length === 0 ? <EmptyState title="No additional contacts" /> : (
          <ul className="divide-y divide-border">{c.contacts.map((x) => (
            <li key={x.id} className="flex items-start justify-between py-2 text-sm"><div><b>{x.name}</b> {x.is_billing && <Badge tone="info">Billing</Badge>}<div className="text-xs text-muted">{[x.role, x.email, x.phone].filter(Boolean).join(" · ")}</div></div>
              {manage && <Button size="sm" variant="ghost" onClick={() => remove(`contacts/${x.id}`)}>Remove</Button>}</li>))}</ul>
        )}
        {manage && <div className="mt-3 grid gap-2 border-t border-border pt-3 sm:grid-cols-2">
          <Input aria-label="Contact name" placeholder="Name" value={contact.name} onChange={(e) => setContact({ ...contact, name: e.target.value })} />
          <Input aria-label="Contact role" placeholder="Role (billing, operations…)" value={contact.role} onChange={(e) => setContact({ ...contact, role: e.target.value })} />
          <Input aria-label="Contact email" placeholder="Email" value={contact.email} onChange={(e) => setContact({ ...contact, email: e.target.value })} />
          <Input aria-label="Contact phone" placeholder="Phone" value={contact.phone} onChange={(e) => setContact({ ...contact, phone: e.target.value })} />
          <Checkbox label="Billing contact" checked={contact.is_billing} onChange={(e) => setContact({ ...contact, is_billing: e.target.checked })} />
          <Button size="sm" disabled={!contact.name.trim()} onClick={() => add("contacts", { name: contact.name, email: n(contact.email), phone: n(contact.phone), role: n(contact.role), is_billing: contact.is_billing })}>Add contact</Button>
        </div>}
      </Card>
      <Card title="Addresses">
        {c.addresses.length === 0 ? <EmptyState title="No saved addresses" /> : (
          <ul className="divide-y divide-border">{c.addresses.map((a) => (
            <li key={a.id} className="flex items-start justify-between py-2 text-sm"><div><Badge tone="brand">{a.kind}</Badge> {a.is_default && <Badge>Default</Badge>} <b>{a.label}</b>
              <div className="text-xs text-muted">{a.line1}{a.line2 ? `, ${a.line2}` : ""}, {a.city} {a.postal_code} {a.country_code}</div></div>
              {manage && <Button size="sm" variant="ghost" onClick={() => remove(`addresses/${a.id}`)}>Remove</Button>}</li>))}</ul>
        )}
        {manage && <div className="mt-3 grid gap-2 border-t border-border pt-3 sm:grid-cols-2">
          <Select aria-label="Address type" value={addr.kind} onChange={(e) => setAddr({ ...addr, kind: e.target.value })}><option value="pickup">Pickup</option><option value="delivery">Delivery</option><option value="billing">Billing</option></Select>
          <Input aria-label="Address label" placeholder="Label (e.g. Warehouse)" value={addr.label} onChange={(e) => setAddr({ ...addr, label: e.target.value })} />
          <Input aria-label="Address line 1" placeholder="Address line" className="sm:col-span-2" value={addr.line1} onChange={(e) => setAddr({ ...addr, line1: e.target.value })} />
          <Input aria-label="City" placeholder="City" value={addr.city} onChange={(e) => setAddr({ ...addr, city: e.target.value })} />
          <Input aria-label="Postal code" placeholder="Postal code" value={addr.postal_code} onChange={(e) => setAddr({ ...addr, postal_code: e.target.value })} />
          <CountrySelect aria-label="Address country" value={addr.country_code} onChange={(x) => setAddr({ ...addr, country_code: x })} />
          <Checkbox label="Default for this type" checked={addr.is_default} onChange={(e) => setAddr({ ...addr, is_default: e.target.checked })} />
          <Button size="sm" disabled={!addr.line1.trim() || !addr.city.trim()} onClick={() => add("addresses", { ...addr, label: n(addr.label), postal_code: n(addr.postal_code) })}>Add address</Button>
        </div>}
      </Card>
    </div>
  );
}

function Activities({ id, manage }: { id: string; manage: boolean }) {
  const { data, reload } = useApi<{ id: string; kind: string; body: string; occurred_at: string; actor_name: string | null }[]>(`/customers/${id}/activities`);
  const [kind, setKind] = useState("note");
  const [body, setBody] = useState("");
  return (
    <Card title="Activity timeline">
      {manage && <div className="mb-4 flex flex-col gap-2 sm:flex-row">
        <Select aria-label="Activity type" value={kind} onChange={(e) => setKind(e.target.value)} className="sm:w-36"><option value="note">Note</option><option value="call">Call</option><option value="email">Email</option><option value="meeting">Meeting</option></Select>
        <Input aria-label="Activity details" placeholder="What happened?" value={body} onChange={(e) => setBody(e.target.value)} />
        <Button disabled={!body.trim()} onClick={async () => { await api(`/customers/${id}/activities`, { body: { kind, body } }); setBody(""); reload(); }}>Log</Button>
      </div>}
      {!data ? <Spinner /> : data.length === 0 ? <EmptyState title="No activity logged" /> : (
        <ul className="divide-y divide-border">{data.map((a) => <li key={a.id} className="flex gap-3 py-2.5 text-sm"><Avatar name={a.actor_name ?? "System"} size="sm" /><div className="min-w-0"><Badge>{a.kind}</Badge> {a.body}<div className="text-xs text-muted">{a.actor_name} · {dateTime(a.occurred_at)}</div></div></li>)}</ul>
      )}
    </Card>
  );
}

type Hist = { shipments?: { id: string; reference: string; status: string; destination: string; created_at: string }[]; quotations?: { id: string; reference: string; status: string; total: string; currency: string }[];
  invoices?: { id: string; number: string | null; status: string; total: string; currency: string; due_date: string | null }[]; tickets?: { id: string; reference: string; subject: string; status: string }[];
  claims?: { id: string; reference: string; status: string; claimed_amount: string; currency: string }[] };

function History({ id }: { id: string }) {
  const { data } = useApi<Hist>(`/customers/${id}/history`);
  if (!data) return <Spinner />;
  const block = (title: string, rows: { key: string; href: string; cells: React.ReactNode[] }[] | undefined) => rows && (
    <Card title={title} bodyClassName="p-0">{rows.length === 0 ? <EmptyState title="None" /> : (
      <table className="w-full text-sm"><tbody>{rows.map((r) => <tr key={r.key} className="border-t border-border first:border-0">{r.cells.map((c, i) => <td key={i} className="px-3 py-2">{i === 0 ? <Link className="font-medium text-brand hover:underline" href={r.href}>{c}</Link> : c}</td>)}</tr>)}</tbody></table>
    )}</Card>
  );
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {block("Shipments", data.shipments?.map((s) => ({ key: s.id, href: `/app/shipments/${s.id}`, cells: [s.reference, s.destination, <StatusBadge key="s" status={s.status} />, date(s.created_at)] })))}
      {block("Quotations", data.quotations?.map((q) => ({ key: q.id, href: `/app/quotations/${q.id}`, cells: [q.reference, money(q.total, q.currency), <StatusBadge key="s" status={q.status} />] })))}
      {block("Invoices", data.invoices?.map((i) => ({ key: i.id, href: `/app/invoices/${i.id}`, cells: [i.number ?? "Draft", money(i.total, i.currency), <StatusBadge key="s" status={i.status} />, date(i.due_date)] })))}
      {block("Tickets", data.tickets?.map((t) => ({ key: t.id, href: `/app/tickets/${t.id}`, cells: [t.reference, t.subject, <StatusBadge key="s" status={t.status} />] })))}
      {block("Claims", data.claims?.map((c) => ({ key: c.id, href: `/app/claims/${c.id}`, cells: [c.reference, money(c.claimed_amount, c.currency), <StatusBadge key="s" status={c.status} />] })))}
    </div>
  );
}

type PortalData = { members: { membership_id: string; email: string; full_name: string; role: string; is_active: boolean; can_view_invoices: boolean; can_book: boolean; last_login_at: string | null }[];
  pending_invitations: { id: string; email: string; full_name: string; expires_at: string }[] };

function PortalAccess({ id }: { id: string }) {
  const { can } = useStaff();
  const toast = useToast();
  const { data, reload } = useApi<PortalData>(`/customers/${id}/portal-users`);
  const [inv, setInv] = useState({ email: "", full_name: "", role: "member", can_view_invoices: false });
  const [err, setErr] = useState<string | null>(null);
  const manage = can("portal_users.manage");
  const patch = async (mid: string, body: object) => { await api(`/customers/${id}/portal-users/${mid}`, { method: "PATCH", body }); reload(); };
  if (!data) return <Spinner />;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Portal users" bodyClassName="p-0">
        {data.members.length === 0 ? <EmptyState title="No portal users yet">Invite the customer's staff to track shipments and upload documents.</EmptyState> : (
          <ul className="divide-y divide-border">{data.members.map((m) => (
            <li key={m.membership_id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
              <div><b>{m.full_name}</b> <Badge tone={m.role === "admin" ? "brand" : "neutral"}>{m.role}</Badge> {!m.is_active && <Badge tone="danger">Suspended</Badge>}
                <div className="text-xs text-muted">{m.email} · last login {dateTime(m.last_login_at)}{m.can_view_invoices ? " · invoices" : ""}</div></div>
              {manage && <div className="flex gap-1">
                <Button size="sm" variant="ghost" onClick={() => patch(m.membership_id, { can_view_invoices: !m.can_view_invoices })}>{m.can_view_invoices ? "Hide invoices" : "Show invoices"}</Button>
                <Button size="sm" variant="ghost" onClick={() => patch(m.membership_id, { is_active: !m.is_active })}>{m.is_active ? "Suspend" : "Reactivate"}</Button>
              </div>}
            </li>))}</ul>
        )}
      </Card>
      <Card title="Invite a portal user">
        {data.pending_invitations.length > 0 && <ul className="mb-3 text-sm">{data.pending_invitations.map((p) => (
          <li key={p.id} className="flex items-center justify-between py-1"><span>{p.full_name} &lt;{p.email}&gt; <span className="text-xs text-muted">expires {dateTime(p.expires_at)}</span></span>
            {manage && <Button size="sm" variant="ghost" onClick={async () => { await api(`/customers/${id}/portal-invitations/${p.id}/revoke`, { method: "POST" }); reload(); }}>Revoke</Button>}</li>))}</ul>}
        {!manage ? <p className="text-sm text-muted">You do not have permission to invite portal users.</p> : (
          <div className="grid gap-2">
            {err && <Alert tone="danger">{err}</Alert>}
            <Field label="Full name"><Input value={inv.full_name} onChange={(e) => setInv({ ...inv, full_name: e.target.value })} /></Field>
            <Field label="Email"><Input type="email" value={inv.email} onChange={(e) => setInv({ ...inv, email: e.target.value })} /></Field>
            <Field label="Role"><Select value={inv.role} onChange={(e) => setInv({ ...inv, role: e.target.value })}><option value="member">Member</option><option value="admin">Account admin</option></Select></Field>
            <Checkbox label="Can view invoices" checked={inv.can_view_invoices} onChange={(e) => setInv({ ...inv, can_view_invoices: e.target.checked })} />
            <Button disabled={!inv.email || !inv.full_name} onClick={async () => {
              setErr(null);
              try { await api(`/customers/${id}/portal-invitations`, { body: inv }); toast("success", "Invitation queued for email"); setInv({ email: "", full_name: "", role: "member", can_view_invoices: false }); reload(); }
              catch (e) { setErr(apiErrors(e).general); }
            }}>Send invitation</Button>
            <p className="text-xs text-muted">The invitation link is single-use and expires. It is emailed only if an email provider is configured.</p>
          </div>
        )}
      </Card>
    </div>
  );
}

type StatementData = { entries: { date: string; type: string; reference: string; currency: string; debit: string | null; credit: string | null; due_date?: string | null }[];
  outstanding: { by_currency: Record<string, string>; overdue_by_currency: Record<string, string> } };

function Statement({ id }: { id: string }) {
  const { data } = useApi<StatementData>(`/customers/${id}/statement`);
  if (!data) return <Spinner />;
  return (
    <Card title={`Account statement — outstanding ${moneyMap(data.outstanding.by_currency)}`} bodyClassName="p-0">
      {data.entries.length === 0 ? <EmptyState title="No invoices or payments yet" /> : (
        <table className="w-full text-sm"><thead><tr className="bg-surface-2 text-left text-xs text-muted"><th className="px-3 py-2">Date</th><th className="px-3 py-2">Type</th><th className="px-3 py-2">Reference</th><th className="px-3 py-2 text-right">Debit</th><th className="px-3 py-2 text-right">Credit</th></tr></thead>
          <tbody>{data.entries.map((e, i) => <tr key={i} className="border-t border-border"><td className="px-3 py-2">{date(e.date)}</td><td className="px-3 py-2">{humanize(e.type)}</td><td className="px-3 py-2">{e.reference}</td>
            <td className="tabular px-3 py-2 text-right">{e.debit ? money(e.debit, e.currency) : ""}</td><td className="tabular px-3 py-2 text-right">{e.credit ? money(e.credit, e.currency) : ""}</td></tr>)}</tbody></table>
      )}
    </Card>
  );
}

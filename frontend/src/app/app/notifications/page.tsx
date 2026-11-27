"use client";

import { useState } from "react";
import { DataTable } from "@/components/data-table";
import { apiErrors } from "@/components/form-helpers";
import { CustomerPicker, type Customer } from "@/components/pickers";
import { Alert, Badge, Button, Card, Checkbox, Dialog, Field, Input, PageHeader, Spinner, StatusBadge, Tabs, Textarea, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { dateTime, humanize } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type N = { id: string; event: string; recipient: string; subject: string; body: string; status: string; provider: string | null; attempts: number; last_error: string | null; created_at: string; sent_at: string | null; delivery_confirmed: boolean };
type Tpl = { events: Record<string, string>; templates: { event: string; subject: string; body: string; is_active: boolean; requires_approval: boolean }[] };

const STATUS_HELP: Record<string, string> = { sent: "Accepted by the email provider (delivery not confirmed)", logged_only: "Development console provider — not emailed", pending_approval: "Waiting for approval before sending",
  queued: "Waiting to send / retry", failed: "Gave up after retries", suppressed: "Email provider disabled", cancelled: "Cancelled" };

export default function Notifications() {
  const { can } = useStaff();
  const toast = useToast();
  const [tab, setTab] = useState("log");
  const [key, setKey] = useState(0);
  const [sel, setSel] = useState<N | null>(null);
  const [send, setSend] = useState(false);
  const [cust, setCust] = useState<Customer | null>(null);
  const [m, setM] = useState({ subject: "", body: "" });
  const [err, setErr] = useState<string | null>(null);
  const act = async (id: string, a: string) => { try { await api(`/notifications/${id}/${a}`, { method: "POST" }); toast("success", humanize(a)); setSel(null); setKey((k) => k + 1); } catch (e) { toast("danger", apiErrors(e).general); } };
  return (
    <>
      <PageHeader title="Notifications" crumbs={[{ label: "Administration" }, { label: "Notifications" }]} subtitle="“Sent” means the provider accepted the message. Delivery is only marked confirmed if the provider reports it."
        actions={can("notifications.send") && <Button onClick={() => setSend(true)}>Send message to customer</Button>} />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "log", label: "Message log" }, { id: "templates", label: "Templates" }]} />
      {tab === "log" ? (
        <DataTable<N> endpoint="/notifications" reloadKey={key} searchPlaceholder="Recipient or subject"
          filters={[{ name: "status", label: "Status", options: Object.keys(STATUS_HELP).map((s) => ({ value: s, label: humanize(s) })) }]}
          columns={[
            { key: "ev", header: "Event", render: (r) => <><div>{humanize(r.event)}</div><div className="text-xs text-muted">{r.subject}</div></> },
            { key: "to", header: "Recipient", render: (r) => r.recipient },
            { key: "st", header: "Status", render: (r) => <span title={STATUS_HELP[r.status]}><StatusBadge status={r.status} /></span> },
            { key: "att", header: "Attempts", mobileHidden: true, render: (r) => <span className="tabular">{r.attempts}</span> },
            { key: "at", header: "Created", mobileHidden: true, render: (r) => dateTime(r.created_at) },
            { key: "act", header: "", render: (r) => <Button size="sm" variant="ghost" onClick={() => setSel(r)}>View</Button> },
          ]} />
      ) : <Templates />}
      <Dialog open={!!sel} onClose={() => setSel(null)} title={sel?.subject ?? ""} wide footer={sel && <>
        {sel.status === "pending_approval" && can("notifications.approve") && <Button onClick={() => act(sel.id, "approve")}>Approve & send</Button>}
        {sel.status === "failed" && can("notifications.send") && <Button onClick={() => act(sel.id, "retry")}>Retry</Button>}
        {["pending_approval", "queued", "failed"].includes(sel.status) && can("notifications.send") && <Button variant="secondary" onClick={() => act(sel.id, "cancel")}>Cancel message</Button>}
      </>}>
        {sel && <div className="grid gap-2 text-sm"><p><b>To:</b> {sel.recipient} · <StatusBadge status={sel.status} /> <span className="text-xs text-muted">{STATUS_HELP[sel.status]}</span></p>
          {sel.last_error && <Alert tone="danger">{sel.last_error}</Alert>}<pre className="whitespace-pre-wrap rounded bg-surface-2 p-3 font-sans">{sel.body}</pre></div>}
      </Dialog>
      <Dialog open={send} onClose={() => setSend(false)} title="Send email to customer" wide footer={<><Button variant="secondary" onClick={() => setSend(false)}>Cancel</Button>
        <Button onClick={async () => { setErr(null); try { const r = await api<{ status: string }>("/notifications/send", { body: { customer_id: cust?.id, ...m } }); toast("success", r.status === "pending_approval" ? "Queued for approval" : "Queued to send"); setSend(false); setKey((k) => k + 1); } catch (e) { setErr(apiErrors(e).general); } }}>Queue message</Button></>}>
        <div className="grid gap-3">{err && <Alert tone="danger">{err}</Alert>}
          <CustomerPicker value={cust} onChange={setCust} required />
          <Field label="Subject"><Input value={m.subject} onChange={(e) => setM({ ...m, subject: e.target.value })} /></Field>
          <Field label="Message"><Textarea className="min-h-40" value={m.body} onChange={(e) => setM({ ...m, body: e.target.value })} /></Field>
          {!can("notifications.approve") && <Alert tone="info">Your message will be held for approval before sending.</Alert>}</div>
      </Dialog>
    </>
  );
}

function Templates() {
  const { can } = useStaff();
  const toast = useToast();
  const { data, reload } = useApi<Tpl>("/notification-templates");
  const [edit, setEdit] = useState<{ event: string; subject: string; body: string; is_active: boolean; requires_approval: boolean } | null>(null);
  if (!data) return <Spinner />;
  const byEvent = Object.fromEntries(data.templates.map((t) => [t.event, t]));
  return (
    <>
      <div className="grid gap-3 md:grid-cols-2">{Object.entries(data.events).filter(([e]) => !["password_reset", "portal_invitation"].includes(e)).map(([ev, label]) => {
        const t = byEvent[ev];
        return (
          <Card key={ev} title={label} actions={<>{t ? (t.is_active ? <Badge tone="success">Active</Badge> : <Badge>Off</Badge>) : <Badge tone="warning">No template</Badge>}{t?.requires_approval && <Badge tone="info">Approval</Badge>}</>}>
            <p className="truncate text-sm">{t?.subject ?? "—"}</p>
            {can("notifications.manage_templates") && <Button className="mt-2" size="sm" variant="secondary" onClick={() => setEdit(t ? { ...t } : { event: ev, subject: label, body: "", is_active: true, requires_approval: false })}>Edit</Button>}
          </Card>
        );
      })}</div>
      <Dialog open={!!edit} onClose={() => setEdit(null)} title={`Template: ${edit?.event ?? ""}`} wide footer={<><Button variant="secondary" onClick={() => setEdit(null)}>Cancel</Button>
        <Button onClick={async () => { await api(`/notification-templates/${edit!.event}`, { method: "PUT", body: edit }); toast("success", "Template saved"); setEdit(null); reload(); }}>Save</Button></>}>
        {edit && <div className="grid gap-3">
          <p className="text-xs text-muted">Placeholders such as {"${customer_name}"}, {"${shipment_ref}"}, {"${tracking_number}"}, {"${invoice_number}"} are filled in automatically. Customer-facing wording should be approved by the company.</p>
          <Field label="Subject"><Input value={edit.subject} onChange={(e) => setEdit({ ...edit, subject: e.target.value })} /></Field>
          <Field label="Body"><Textarea className="min-h-48 font-mono text-xs" value={edit.body} onChange={(e) => setEdit({ ...edit, body: e.target.value })} /></Field>
          <Checkbox label="Active" checked={edit.is_active} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} />
          <Checkbox label="Require human approval before sending" checked={edit.requires_approval} onChange={(e) => setEdit({ ...edit, requires_approval: e.target.checked })} />
        </div>}
      </Dialog>
    </>
  );
}

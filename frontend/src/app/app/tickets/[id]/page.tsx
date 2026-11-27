"use client";

import Link from "next/link";
import { use, useState } from "react";
import { DocumentsPanel } from "@/components/documents-panel";
import { apiErrors } from "@/components/form-helpers";
import { UserSelect } from "@/components/pickers";
import { Alert, Avatar, Badge, Button, Card, Checkbox, ErrorBox, Field, KV, PageHeader, Select, Spinner, StatusBadge, Textarea, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { TICKET_STATUSES } from "@/lib/constants";
import { dateTime, humanize } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type T = { id: string; reference: string; customer_id: string; customer_name: string; shipment_id: string | null; shipment_reference?: string | null; category: string; priority: string; subject: string;
  description: string; status: string; source: string; assigned_to_id: string | null; due_at: string | null; overdue: boolean; resolution: string | null; escalated: boolean; version: number; created_at: string;
  messages: { id: string; body: string; is_internal: boolean; channel: string; created_at: string; author: string; from_customer: boolean }[] };

export default function TicketDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useStaff();
  const toast = useToast();
  const { data: t, error, loading, reload } = useApi<T>(`/tickets/${id}`);
  const [msg, setMsg] = useState("");
  const [internal, setInternal] = useState(false);
  const [form, setForm] = useState<{ status: string; priority: string; assigned_to_id: string; resolution: string; escalated: boolean } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  if (error) return <ErrorBox error={error} />;
  if (loading || !t) return <Spinner />;
  const f = form ?? { status: t.status, priority: t.priority, assigned_to_id: t.assigned_to_id ?? "", resolution: t.resolution ?? "", escalated: t.escalated };
  const manage = can("tickets.manage");
  return (
    <>
      <PageHeader title={`${t.reference} — ${t.subject}`} subtitle={<><Link className="text-brand hover:underline" href={`/app/customers/${t.customer_id}`}>{t.customer_name}</Link>{t.shipment_id && <> · <Link className="text-brand hover:underline" href={`/app/shipments/${t.shipment_id}`}>{t.shipment_reference}</Link></>}</>}
        crumbs={[{ label: "Tickets", href: "/app/tickets" }, { label: t.reference }]} actions={<><StatusBadge status={t.status} />{t.overdue && <Badge tone="danger">Overdue</Badge>}{t.escalated && <Badge tone="warning">Escalated</Badge>}</>} />
      {err && <div className="mb-4"><Alert tone="danger">{err}</Alert></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="grid content-start gap-4 lg:col-span-2">
          <Card title="Conversation">
            <div className="mb-3 rounded-md bg-surface-2 p-3 text-sm"><p className="mb-1 text-xs text-muted">Original request · {dateTime(t.created_at)} · via {t.source}</p><p className="whitespace-pre-wrap">{t.description}</p></div>
            <ul className="grid gap-2">{t.messages.map((m) => (
              <li key={m.id} className="flex gap-3">
                <Avatar name={m.author} size="sm" />
                <div className={`min-w-0 flex-1 rounded-xl border p-3 text-sm ${m.is_internal ? "border-amber-300 bg-warning-bg" : m.from_customer ? "border-border bg-surface" : "border-brand/20 bg-brand-50"}`}>
                  <p className="mb-1 text-xs text-muted"><b className="text-text">{m.author}</b> · {dateTime(m.created_at)} {m.is_internal && <b className="text-warning">· Internal note (not visible to customer)</b>}</p>
                  <p className="whitespace-pre-wrap">{m.body}</p>
                </div>
              </li>
            ))}</ul>
            {manage && t.status !== "closed" && <div className="mt-4 grid gap-2">
              <Textarea aria-label="Reply" placeholder={internal ? "Internal note for colleagues" : "Reply to the customer"} value={msg} onChange={(e) => setMsg(e.target.value)} />
              <div className="flex items-center justify-between"><Checkbox label="Internal note" checked={internal} onChange={(e) => setInternal(e.target.checked)} />
                <Button disabled={!msg.trim()} onClick={async () => { await api(`/tickets/${id}/messages`, { body: { body: msg, is_internal: internal } }); setMsg(""); toast("success", internal ? "Note added" : "Reply sent"); reload(); }}>{internal ? "Add note" : "Send reply"}</Button></div>
            </div>}
          </Card>
          <DocumentsPanel scope={{ ticket_id: id }} title="Attachments" />
        </div>
        <Card title="Ticket">
          <KV cols={1} items={[["Category", humanize(t.category)], ["Due", dateTime(t.due_at)]]} />
          {manage && <div className="mt-4 grid gap-3 border-t border-border pt-3">
            <Field label="Status"><Select value={f.status} onChange={(e) => setForm({ ...f, status: e.target.value })}>{TICKET_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}</Select></Field>
            <Field label="Priority"><Select value={f.priority} onChange={(e) => setForm({ ...f, priority: e.target.value })}>{["low", "normal", "high", "urgent"].map((p) => <option key={p} value={p}>{p}</option>)}</Select></Field>
            <Field label="Assigned to"><UserSelect permission="tickets.manage" value={f.assigned_to_id} onChange={(x) => setForm({ ...f, assigned_to_id: x })} /></Field>
            <Checkbox label="Escalated" checked={f.escalated} onChange={(e) => setForm({ ...f, escalated: e.target.checked })} />
            {["resolved", "closed"].includes(f.status) && <Field label="Resolution" required><Textarea value={f.resolution} onChange={(e) => setForm({ ...f, resolution: e.target.value })} /></Field>}
            <Button onClick={async () => { setErr(null); try { await api(`/tickets/${id}`, { method: "PATCH", body: { version: t.version, ...f, assigned_to_id: f.assigned_to_id || null, resolution: f.resolution || null } }); toast("success", "Ticket updated"); setForm(null); reload(); } catch (e) { setErr(apiErrors(e).general); } }}>Save</Button>
            {t.shipment_id && can("claims.manage") && ["damaged_shipment", "missing_shipment"].includes(t.category) && <Link className="text-sm text-brand hover:underline" href={`/app/claims?new=${t.shipment_id}`}>Open a claim for this shipment</Link>}
          </div>}
        </Card>
      </div>
    </>
  );
}

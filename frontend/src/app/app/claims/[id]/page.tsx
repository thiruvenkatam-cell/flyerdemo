"use client";

import Link from "next/link";
import { use, useState } from "react";
import { DocumentsPanel } from "@/components/documents-panel";
import { apiErrors } from "@/components/form-helpers";
import { UserSelect } from "@/components/pickers";
import { Alert, Button, Card, Checkbox, Dialog, ErrorBox, Field, Input, KV, PageHeader, Select, Spinner, StatusBadge, Textarea, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { dateTime, humanize, money } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type C = { id: string; reference: string; customer_id: string; customer_name: string; category: string; description: string; declared_value: string | null; claimed_amount: string; currency: string;
  requested_remedy: string; policy_snapshot: Record<string, string | number | null> | null; liability_cap: string | null; filed_within_deadline: boolean | null; status: string; assigned_to_id: string | null;
  assigned_to_name: string | null; investigation_notes: string | null; proposed_amount: string | null; decision: string | null; decision_reason: string | null; approved_amount: string | null; version: number; created_at: string;
  shipment: { id: string; reference: string; status: string }; history: { action: string; amount: string | null; rationale: string | null; actor_name: string | null; at: string }[] };

export default function ClaimDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useStaff();
  const toast = useToast();
  const { data: c, error, loading, reload } = useApi<C>(`/claims/${id}`);
  const [notes, setNotes] = useState<string | null>(null);
  const [owner, setOwner] = useState<string | null>(null);
  const [dlg, setDlg] = useState<null | "propose" | "decide" | "paid">(null);
  const [v, setV] = useState({ amount: "", rationale: "", decision: "approved", exceed: false, ref: "" });
  const [err, setErr] = useState<string | null>(null);
  if (error) return <ErrorBox error={error} />;
  if (loading || !c) return <Spinner />;
  const run = async (path: string, body: object, msg: string, method = "POST") => {
    setErr(null);
    try { await api(`/claims/${id}${path}`, { method, body }); toast("success", msg); setDlg(null); } catch (e) { setErr(apiErrors(e).general); } finally { reload(); }
  };
  const p = c.policy_snapshot;
  return (
    <>
      <PageHeader title={c.reference} subtitle={<><Link className="text-brand hover:underline" href={`/app/customers/${c.customer_id}`}>{c.customer_name}</Link> · <Link className="text-brand hover:underline" href={`/app/shipments/${c.shipment.id}`}>{c.shipment.reference}</Link></>}
        crumbs={[{ label: "Claims", href: "/app/claims" }, { label: c.reference }]}
        actions={<>
          <StatusBadge status={c.status} />
          {can("claims.manage") && ["submitted", "under_investigation", "awaiting_info"].includes(c.status) && <Button onClick={() => { setV({ ...v, amount: c.claimed_amount }); setDlg("propose"); }}>Propose settlement</Button>}
          {can("claims.approve") && c.status === "pending_approval" && <Button onClick={() => { setV({ ...v, amount: c.proposed_amount ?? "" }); setDlg("decide"); }}>Decide</Button>}
          {(can("claims.approve") || can("costs.manage")) && ["approved", "partially_approved"].includes(c.status) && <Button onClick={() => setDlg("paid")}>Mark paid</Button>}
          {can("claims.manage") && ["paid", "rejected", "approved", "partially_approved", "withdrawn"].includes(c.status) && <Button variant="secondary" onClick={() => run("", { version: c.version, status: "closed" }, "Claim closed", "PATCH")}>Close</Button>}
        </>} />
      {err && <div className="mb-4"><Alert tone="danger">{err}</Alert></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="grid content-start gap-4 lg:col-span-2">
          <Card title="Claim"><KV items={[["Category", humanize(c.category)], ["Requested remedy", humanize(c.requested_remedy)], ["Claimed", money(c.claimed_amount, c.currency)],
            ["Declared value", c.declared_value ? money(c.declared_value, c.currency) : "—"], ["Filed", dateTime(c.created_at)], ["Within filing deadline", c.filed_within_deadline === null ? "Unknown (no policy deadline)" : c.filed_within_deadline ? "Yes" : "No"],
            ["Description", c.description]]} /></Card>
          <Card title="Investigation (internal only)">
            <div className="grid gap-3">
              <Field label="Assigned to"><UserSelect permission="claims.manage" value={owner ?? c.assigned_to_id ?? ""} onChange={setOwner} /></Field>
              <Field label="Investigation notes"><Textarea className="min-h-32" value={notes ?? c.investigation_notes ?? ""} onChange={(e) => setNotes(e.target.value)} disabled={!can("claims.manage")} /></Field>
              {can("claims.manage") && <div className="flex gap-2">
                <Button size="sm" onClick={() => run("", { version: c.version, investigation_notes: notes ?? c.investigation_notes, assigned_to_id: (owner ?? c.assigned_to_id) || null, ...(c.status === "submitted" ? { status: "under_investigation" } : {}) }, "Saved", "PATCH")}>Save</Button>
                {["submitted", "under_investigation"].includes(c.status) && <Button size="sm" variant="secondary" onClick={() => run("", { version: c.version, status: "awaiting_info" }, "Marked awaiting customer info", "PATCH")}>Awaiting customer info</Button>}
              </div>}
            </div>
          </Card>
          <DocumentsPanel scope={{ claim_id: id }} title="Evidence" />
        </div>
        <div className="grid content-start gap-4">
          <Card title="Policy">
            {!p ? <p className="text-sm text-muted">No claim policy configured — decide case by case.</p> : <KV cols={1} items={[["Policy", `${p.name} (${p.code})`], ["Per kg cap", p.max_liability_per_kg ? money(String(p.max_liability_per_kg), String(p.currency)) : "—"],
              ["Per shipment cap", p.max_liability_per_shipment ? money(String(p.max_liability_per_shipment), String(p.currency)) : "—"], ["Calculated cap", c.liability_cap ? money(c.liability_cap, c.currency) : "Not determinable"], ["Terms", p.terms as string]]} />}
          </Card>
          <Card title="Decision history">{c.history.length === 0 ? <p className="text-sm text-muted">No decisions yet.</p> : <ul className="grid gap-2 text-sm">{c.history.map((h, i) => <li key={i}><b>{humanize(h.action)}</b> {h.amount && money(h.amount, c.currency)}<div className="text-xs text-muted">{h.actor_name} · {dateTime(h.at)}</div>{h.rationale && <div className="text-xs">{h.rationale}</div>}</li>)}</ul>}</Card>
        </div>
      </div>
      <Dialog open={dlg === "propose"} onClose={() => setDlg(null)} title="Propose settlement" footer={<><Button variant="secondary" onClick={() => setDlg(null)}>Cancel</Button><Button onClick={() => run("/propose", { amount: v.amount, rationale: v.rationale }, "Sent for approval")}>Send for approval</Button></>}>
        <div className="grid gap-3"><Alert tone="info">A different person with claim-approval permission must approve the settlement.</Alert>
          <Field label="Proposed amount"><Input inputMode="decimal" value={v.amount} onChange={(e) => setV({ ...v, amount: e.target.value })} /></Field>
          <Field label="Rationale" required><Textarea value={v.rationale} onChange={(e) => setV({ ...v, rationale: e.target.value })} /></Field></div>
      </Dialog>
      <Dialog open={dlg === "decide"} onClose={() => setDlg(null)} title="Decide claim" footer={<><Button variant="secondary" onClick={() => setDlg(null)}>Cancel</Button><Button onClick={() => run("/decide", { decision: v.decision, amount: v.decision === "rejected" ? null : v.amount, reason: v.rationale, exceed_policy_cap: v.exceed }, "Decision recorded")}>Record decision</Button></>}>
        <div className="grid gap-3">
          <p className="text-sm">Proposed: <b>{money(c.proposed_amount, c.currency)}</b>{c.liability_cap && <> · policy cap {money(c.liability_cap, c.currency)}</>}</p>
          <Field label="Decision"><Select value={v.decision} onChange={(e) => setV({ ...v, decision: e.target.value })}><option value="approved">Approve</option><option value="partially_approved">Partially approve</option><option value="rejected">Reject</option></Select></Field>
          {v.decision !== "rejected" && <Field label="Approved amount"><Input inputMode="decimal" value={v.amount} onChange={(e) => setV({ ...v, amount: e.target.value })} /></Field>}
          <Field label="Reason (shared with customer)" required><Textarea value={v.rationale} onChange={(e) => setV({ ...v, rationale: e.target.value })} /></Field>
          {c.liability_cap && Number(v.amount) > Number(c.liability_cap) && <Checkbox label="I am approving an explicit exception above the policy cap" checked={v.exceed} onChange={(e) => setV({ ...v, exceed: e.target.checked })} />}
        </div>
      </Dialog>
      <Dialog open={dlg === "paid"} onClose={() => setDlg(null)} title="Mark compensation paid" footer={<><Button variant="secondary" onClick={() => setDlg(null)}>Cancel</Button><Button onClick={() => run("/mark-paid", { payment_reference: v.ref }, "Marked paid; cost recorded on shipment")}>Confirm</Button></>}>
        <Field label="Payment reference" required><Input value={v.ref} onChange={(e) => setV({ ...v, ref: e.target.value })} /></Field>
      </Dialog>
    </>
  );
}

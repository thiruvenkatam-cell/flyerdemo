"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { CurrencySelect } from "@/components/pickers";
import { Alert, Button, Card, Dialog, EmptyState, ErrorBox, Field, Input, PageHeader, Select, Spinner, StatusBadge, Textarea, useToast } from "@/components/ui";
import { api, type Page } from "@/lib/api";
import { date, humanize, money } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type C = { id: string; reference: string; shipment_id: string; category: string; status: string; claimed_amount: string; currency: string; requested_remedy: string; decision: string | null;
  decision_reason: string | null; approved_amount: string | null; created_at: string; policy_terms: string | null };

function Claims() {
  const toast = useToast();
  const sp = useSearchParams();
  const { data, error, loading, reload } = useApi<C[]>("/portal/claims");
  const { data: ships } = useApi<Page<{ id: string; reference: string; destination: string }>>("/portal/shipments?page_size=100");
  const [open, setOpen] = useState(false);
  const [v, setV] = useState({ shipment_id: "", category: "damage", description: "", claimed_amount: "", currency: "INR", requested_remedy: "compensation" });
  const [files, setFiles] = useState<FileList | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { const s = sp.get("shipment"); if (s) { setV((x) => ({ ...x, shipment_id: s })); setOpen(true); } }, [sp]);
  const submit = async () => {
    setBusy(true); setErr(null);
    try {
      const c = await api<{ id: string; reference: string }>("/portal/claims", { body: v });
      for (const f of Array.from(files || [])) {
        const form = new FormData(); form.append("file", f); form.append("document_type_code", "damage_evidence");
        await api(`/portal/claims/${c.id}/documents`, { form });
      }
      toast("success", `Claim ${c.reference} submitted`); setOpen(false); reload();
    } catch (e) { setErr(apiErrors(e).general); } finally { setBusy(false); }
  };
  return (
    <>
      <PageHeader title="Claims" subtitle="Report loss or damage. Every claim is reviewed by our team under the applicable liability policy." actions={<Button onClick={() => setOpen(true)}>Submit a claim</Button>} />
      {error ? <ErrorBox error={error} /> : loading || !data ? <Spinner /> : data.length === 0 ? <Card><EmptyState title="No claims" /></Card> : (
        <div className="grid gap-3">{data.map((c) => (
          <Card key={c.id} title={`${c.reference} · ${humanize(c.category)}`} actions={<StatusBadge status={c.status} />}>
            <p className="text-sm">Claimed {money(c.claimed_amount, c.currency)} ({humanize(c.requested_remedy)}) · filed {date(c.created_at)}</p>
            {c.decision && <p className="mt-1 text-sm">Decision: <b>{humanize(c.decision)}</b>{c.approved_amount && Number(c.approved_amount) > 0 ? ` — ${money(c.approved_amount, c.currency)}` : ""}{c.decision_reason ? `. ${c.decision_reason}` : ""}</p>}
            {c.policy_terms && <details className="mt-1 text-xs text-muted"><summary className="cursor-pointer">Policy terms</summary>{c.policy_terms}</details>}
          </Card>
        ))}</div>
      )}
      <Dialog open={open} onClose={() => setOpen(false)} title="Submit a claim" wide footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button loading={busy} disabled={!v.shipment_id || !v.claimed_amount || v.description.length < 10} onClick={submit}>Submit claim</Button></>}>
        <div className="grid gap-3 sm:grid-cols-2">
          {err && <div className="sm:col-span-2"><Alert tone="danger">{err}</Alert></div>}
          <Field label="Shipment" required className="sm:col-span-2"><Select value={v.shipment_id} onChange={(e) => setV({ ...v, shipment_id: e.target.value })}><option value="">Choose…</option>{ships?.items.map((s) => <option key={s.id} value={s.id}>{s.reference} — {s.destination}</option>)}</Select></Field>
          <Field label="What happened?"><Select value={v.category} onChange={(e) => setV({ ...v, category: e.target.value })}><option value="damage">Damaged</option><option value="loss">Lost</option><option value="shortage">Items missing</option><option value="delay">Delay</option><option value="other">Other</option></Select></Field>
          <Field label="What would you like?"><Select value={v.requested_remedy} onChange={(e) => setV({ ...v, requested_remedy: e.target.value })}><option value="compensation">Compensation</option><option value="refund">Refund of charges</option><option value="replacement">Replacement</option><option value="other">Other</option></Select></Field>
          <Field label="Amount claimed" required><Input inputMode="decimal" value={v.claimed_amount} onChange={(e) => setV({ ...v, claimed_amount: e.target.value })} /></Field>
          <Field label="Currency"><CurrencySelect value={v.currency} onChange={(x) => setV({ ...v, currency: x })} /></Field>
          <Field label="Description" required hint="At least 10 characters" className="sm:col-span-2"><Textarea value={v.description} onChange={(e) => setV({ ...v, description: e.target.value })} /></Field>
          <Field label="Photos / documents (optional)" className="sm:col-span-2"><input type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.webp" onChange={(e) => setFiles(e.target.files)} /></Field>
        </div>
      </Dialog>
    </>
  );
}

export default function Page() { return <Suspense><Claims /></Suspense>; }

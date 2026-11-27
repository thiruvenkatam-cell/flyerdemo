"use client";

import { Download } from "lucide-react";
import { useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { CountrySelect } from "@/components/pickers";
import { Alert, Button, Card, ConfirmDialog, Dialog, EmptyState, ErrorBox, Field, Input, PageHeader, Spinner, StatusBadge, Textarea, useToast } from "@/components/ui";
import { api, downloadUrl } from "@/lib/api";
import { usePortal } from "@/lib/auth";
import { date, money } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type Q = { id: string; reference: string; status: string; origin: string; destination: string; chargeable_weight_kg: string; package_count: number; currency: string; items: { description: string; amount: string }[];
  subtotal: string; tax_total: string; total: string; valid_until: string; transit_days_min: number | null; transit_days_max: number | null; exclusions: string | null; conditions: string | null; customer_notes: string | null };

export default function Quotes() {
  const { user } = usePortal();
  const toast = useToast();
  const { data, error, loading, reload } = useApi<Q[]>("/portal/quotations");
  const [act, setAct] = useState<{ q: Q; accept: boolean } | null>(null);
  const [reason, setReason] = useState("");
  const [req, setReq] = useState(false);
  const [r, setR] = useState({ origin_country: "IN", origin_city: "", destination_country: "", destination_city: "", approx_weight_kg: "", parcel_type: "", notes: "" });
  const [err, setErr] = useState<string | null>(null);
  return (
    <>
      <PageHeader title="Quotations" actions={<Button onClick={() => { setReq(true); setErr(null); }}>Request a quote</Button>} />
      {error ? <ErrorBox error={error} /> : loading || !data ? <Spinner /> : data.length === 0 ? <Card><EmptyState title="No quotations yet" /></Card> : (
        <div className="grid gap-3">{data.map((q) => (
          <Card key={q.id} title={<span>{q.reference} <span className="font-normal text-muted">· {q.origin} → {q.destination}</span></span>} actions={<StatusBadge status={q.status} />}>
            <ul className="grid gap-1 text-sm">{q.items.map((i, k) => <li key={k} className="flex justify-between"><span className="text-muted">{i.description}</span><span className="tabular">{money(i.amount, q.currency)}</span></li>)}
              <li className="flex justify-between border-t border-border pt-1"><span>Tax</span><span className="tabular">{money(q.tax_total, q.currency)}</span></li>
              <li className="flex justify-between font-semibold"><span>Total</span><span className="tabular">{money(q.total, q.currency)}</span></li></ul>
            <p className="mt-2 text-xs text-muted">{q.package_count} pcs · {q.chargeable_weight_kg} kg chargeable · valid until {date(q.valid_until)}{q.transit_days_min ? ` · est. ${q.transit_days_min}–${q.transit_days_max} business days (not guaranteed)` : ""}</p>
            {q.exclusions && <p className="mt-1 text-xs">Excludes: {q.exclusions}</p>}
            {q.customer_notes && <p className="mt-1 text-xs">{q.customer_notes}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              <a href={downloadUrl(`/portal/quotations/${q.id}/pdf`)} className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-surface px-2.5 text-[13px] hover:bg-surface-2"><Download className="h-4 w-4" /> PDF</a>
              {q.status === "sent" && <><Button size="sm" onClick={() => setAct({ q, accept: true })}>Accept</Button><Button size="sm" variant="secondary" onClick={() => setAct({ q, accept: false })}>Decline</Button></>}
            </div>
          </Card>
        ))}</div>
      )}
      <ConfirmDialog open={!!act} onClose={() => setAct(null)} title={act?.accept ? `Accept ${act.q.reference}?` : `Decline ${act?.q.reference}?`} confirmLabel={act?.accept ? "Accept quotation" : "Decline"} danger={!act?.accept}
        message={act?.accept ? "Accepting confirms you agree to these charges and conditions. Our team will then arrange the booking with you." : undefined}
        onConfirm={async () => { try { await api(`/portal/quotations/${act!.q.id}/respond`, { body: { accept: act!.accept, reason: reason || null } }); toast("success", act!.accept ? "Quotation accepted" : "Quotation declined"); } catch (e) { toast("danger", apiErrors(e).general); } setAct(null); reload(); }}>
        {!act?.accept && <div className="mt-3"><Field label="Reason (optional)"><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field></div>}
      </ConfirmDialog>
      <Dialog open={req} onClose={() => setReq(false)} title="Request a quotation" footer={<><Button variant="secondary" onClick={() => setReq(false)}>Cancel</Button><Button onClick={async () => {
        setErr(null);
        try { const x = await api<{ reference: string; message: string }>("/portal/quotation-requests", { body: { customer_id: user!.accounts[0].customer_id, ...r, parcel_type: r.parcel_type || null, notes: r.notes || null } }); toast("success", `${x.reference}: ${x.message}`); setReq(false); }
        catch (e) { setErr(apiErrors(e).general); }
      }}>Send request</Button></>}>
        <div className="grid gap-3 sm:grid-cols-2">
          {err && <div className="sm:col-span-2"><Alert tone="danger">{err}</Alert></div>}
          <Field label="From country"><CountrySelect value={r.origin_country} onChange={(x) => setR({ ...r, origin_country: x })} /></Field>
          <Field label="From city"><Input value={r.origin_city} onChange={(e) => setR({ ...r, origin_city: e.target.value })} /></Field>
          <Field label="To country"><CountrySelect value={r.destination_country} onChange={(x) => setR({ ...r, destination_country: x })} /></Field>
          <Field label="To city"><Input value={r.destination_city} onChange={(e) => setR({ ...r, destination_city: e.target.value })} /></Field>
          <Field label="Approx. weight (kg)"><Input inputMode="decimal" value={r.approx_weight_kg} onChange={(e) => setR({ ...r, approx_weight_kg: e.target.value })} /></Field>
          <Field label="What is it?"><Input value={r.parcel_type} onChange={(e) => setR({ ...r, parcel_type: e.target.value })} /></Field>
          <Field label="Dimensions / notes" className="sm:col-span-2"><Textarea value={r.notes} onChange={(e) => setR({ ...r, notes: e.target.value })} /></Field>
        </div>
      </Dialog>
    </>
  );
}

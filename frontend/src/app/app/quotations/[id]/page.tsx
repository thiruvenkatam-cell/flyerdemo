"use client";

import { Download } from "lucide-react";
import Link from "next/link";
import { use, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { emptyPkg } from "@/components/pickers";
import { QuoteForm, quotePayload, type QuoteValues } from "@/components/quote-form";
import { Alert, Badge, Button, Card, ConfirmDialog, Dialog, ErrorBox, Field, Input, KV, LinkButton, PageHeader, Spinner, StatusBadge, Tabs, useToast } from "@/components/ui";
import { api, downloadUrl } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { date, dateTime, money } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useReference } from "@/lib/reference";

type Q = { id: string; reference: string; revision: number; customer_id: string; customer_name: string; lead_id: string | null; status: string; origin_country: string; origin_city: string | null;
  origin_postal_code: string | null; destination_country: string; destination_city: string | null; destination_postal_code: string | null; shipment_type: string; contents_description: string | null;
  service_id: string; shipping_term_id: string | null; currency: string; package_count: number; actual_weight_kg: string; volumetric_weight_kg: string; chargeable_weight_kg: string; volumetric_divisor: number;
  base_charge: string; surcharge_total: string; discount_amount: string; subtotal: string; tax_rate_percent: string; tax_total: string; total: string; internal_cost_estimate?: string | null;
  estimated_margin?: string | null; pricing_source: string; valid_until: string; transit_days_min: number | null; transit_days_max: number | null; exclusions: string | null; conditions: string | null;
  customer_notes: string | null; internal_notes: string | null; discount_reason: string | null; sent_at: string | null; responded_at: string | null; response_by: string | null; rejection_reason: string | null;
  version: number; created_at: string; items: { kind: string; description: string; amount: string }[]; packages: { quantity: number; length_cm: string; width_cm: string; height_cm: string; weight_kg: string }[] };

export default function QuoteDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useStaff();
  const { ref } = useReference();
  const toast = useToast();
  const { data: q, error, loading, reload } = useApi<Q>(`/quotations/${id}`);
  const [tab, setTab] = useState("summary");
  const [err, setErr] = useState<string | null>(null);
  const [dialog, setDialog] = useState<null | "reject" | "cancel" | "accept">(null);
  const [text, setText] = useState("");
  if (error) return <ErrorBox error={error} />;
  if (loading || !q) return <Spinner />;
  const manage = can("quotations.manage");
  const editable = ["draft", "pending_approval", "approved"].includes(q.status) && manage;
  const svc = ref?.services.find((s) => s.id === q.service_id);
  const term = ref?.shipping_terms.find((t) => t.id === q.shipping_term_id);

  const act = async (path: string, body?: object, msg?: string) => {
    setErr(null);
    try { await api(`/quotations/${id}/${path}`, { method: "POST", body: body ?? {} }); if (msg) toast("success", msg); setDialog(null); setText(""); }
    catch (e) { setErr(apiErrors(e).general); setDialog(null); } finally { reload(); }
  };

  const initial: QuoteValues = {
    customer: { id: q.customer_id, code: "", display_name: q.customer_name, email: null, preferred_currency: q.currency }, lead_id: q.lead_id, origin_country: q.origin_country, origin_city: q.origin_city ?? "",
    origin_postal_code: q.origin_postal_code ?? "", destination_country: q.destination_country, destination_city: q.destination_city ?? "", destination_postal_code: q.destination_postal_code ?? "",
    service_id: q.service_id, shipping_term_id: q.shipping_term_id ?? "", currency: q.currency, shipment_type: q.shipment_type, contents_description: q.contents_description ?? "",
    packages: q.packages.length ? q.packages.map((p) => ({ quantity: p.quantity, length_cm: p.length_cm, width_cm: p.width_cm, height_cm: p.height_cm, weight_kg: p.weight_kg })) : [emptyPkg()],
    extra_charges: q.items.filter((i) => i.kind === "handling" || i.kind === "other").map((i) => ({ description: i.description, amount: i.amount, kind: i.kind, taxable: true })),
    discount_amount: Number(q.discount_amount) ? q.discount_amount : "", discount_reason: q.discount_reason ?? "", manual: q.pricing_source === "manual",
    manual_base_charge: q.pricing_source === "manual" ? q.base_charge : "", tax_rate_percent: q.tax_rate_percent, exclusions: q.exclusions ?? "", conditions: q.conditions ?? "",
    customer_notes: q.customer_notes ?? "", internal_notes: q.internal_notes ?? "", valid_until: q.valid_until,
  };

  return (
    <>
      <PageHeader title={`${q.reference}`} subtitle={<>Revision {q.revision} · <Link className="text-brand hover:underline" href={`/app/customers/${q.customer_id}`}>{q.customer_name}</Link></>}
        crumbs={[{ label: "Quotations", href: "/app/quotations" }, { label: q.reference }]}
        actions={<>
          <a href={downloadUrl(`/quotations/${id}/pdf`)} className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border bg-surface px-3 text-sm hover:bg-surface-2"><Download className="h-4 w-4" /> PDF</a>
          {manage && q.status === "draft" && <Button onClick={() => act("submit", undefined, "Submitted")}>Submit</Button>}
          {can("quotations.approve_discount") && q.status === "pending_approval" && <><Button onClick={() => act("discount-decision", { approve: true }, "Discount approved")}>Approve discount</Button>
            <Button variant="secondary" onClick={() => act("discount-decision", { approve: false }, "Returned to draft")}>Reject discount</Button></>}
          {manage && q.status === "approved" && <Button onClick={() => act("send", undefined, "Marked as sent; customer notified")}>Send to customer</Button>}
          {manage && q.status === "sent" && <><Button onClick={() => setDialog("accept")}>Record acceptance</Button><Button variant="secondary" onClick={() => setDialog("reject")}>Record rejection</Button></>}
          {can("bookings.manage") && q.status === "accepted" && <LinkButton href={`/app/bookings/new?quotation=${q.id}`}>Convert to booking</LinkButton>}
          {manage && !["converted", "cancelled"].includes(q.status) && <Button variant="ghost" onClick={() => setDialog("cancel")}>Cancel</Button>}
        </>} />
      {err && <div className="mb-4"><Alert tone="danger">{err}</Alert></div>}
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "summary", label: "Summary" }, { id: "edit", label: "Edit / revise", hidden: !editable }, { id: "revisions", label: "Revision history" }]} />
      {tab === "summary" && (
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="grid gap-4 lg:col-span-2">
            <Card title="Details"><KV items={[["Status", <StatusBadge key="s" status={q.status} />], ["Route", `${q.origin_city ?? ""} ${q.origin_country} → ${q.destination_city ?? ""} ${q.destination_country}`],
              ["Service", svc ? `${svc.name}` : q.service_id], ["Shipping term", term ? `${term.code} — duties: ${term.duties_payer}, taxes: ${term.taxes_payer}` : "Not set"],
              ["Weights", `${q.package_count} pcs · actual ${q.actual_weight_kg} kg · volumetric ${q.volumetric_weight_kg} kg (÷${q.volumetric_divisor}) · chargeable ${q.chargeable_weight_kg} kg`],
              ["Transit estimate", q.transit_days_min ? `${q.transit_days_min}–${q.transit_days_max} business days` : "—"], ["Valid until", date(q.valid_until)], ["Pricing source", q.pricing_source === "manual" ? "Manual base charge" : "Rate card"],
              ["Sent", dateTime(q.sent_at)], ["Customer response", q.responded_at ? `${q.status} by ${q.response_by ?? "customer"} on ${dateTime(q.responded_at)}` : "—"], ["Rejection reason", q.rejection_reason],
              ["Exclusions", q.exclusions], ["Conditions", q.conditions], ["Internal notes", q.internal_notes]]} /></Card>
          </div>
          <Card title="Charges">
            <ul className="grid gap-1 text-sm">{q.items.map((i, k) => <li key={k} className="flex justify-between gap-2"><span className="text-muted">{i.description}</span><span className="tabular">{money(i.amount, q.currency)}</span></li>)}
              <li className="flex justify-between border-t border-border pt-1"><span>Subtotal</span><span className="tabular">{money(q.subtotal, q.currency)}</span></li>
              <li className="flex justify-between"><span className="text-muted">Tax {q.tax_rate_percent}%</span><span className="tabular">{money(q.tax_total, q.currency)}</span></li>
              <li className="flex justify-between text-base font-semibold"><span>Total</span><span className="tabular">{money(q.total, q.currency)}</span></li></ul>
            {"internal_cost_estimate" in q && <div className="mt-3 rounded-md bg-surface-2 p-2 text-xs">Internal cost estimate: {money(q.internal_cost_estimate, q.currency)}<br />Estimated margin: <b>{money(q.estimated_margin, q.currency)}</b>
              <br /><span className="text-muted">Restricted to users with margin access.</span></div>}
            {q.discount_reason && <p className="mt-2 text-xs"><Badge tone="warning">Discount</Badge> {q.discount_reason}</p>}
          </Card>
        </div>
      )}
      {tab === "edit" && editable && (
        <>
          <Alert tone="info">Saving creates a new revision. Any discount approval is cleared and must be requested again.</Alert>
          <div className="mt-4"><QuoteForm lockCustomer initial={initial} submitLabel="Save new revision" onSubmit={async (v) => {
            await api(`/quotations/${id}`, { method: "PUT", body: { ...quotePayload(v), customer_id: q.customer_id, version: q.version } });
            toast("success", "New revision saved"); setTab("summary"); reload();
          }} /></div>
        </>
      )}
      {tab === "revisions" && <Revisions id={id} />}
      <Dialog open={dialog === "accept" || dialog === "reject"} onClose={() => setDialog(null)} title={dialog === "accept" ? "Record customer acceptance" : "Record customer rejection"}
        footer={<><Button variant="secondary" onClick={() => setDialog(null)}>Cancel</Button><Button onClick={() => act("respond", { accept: dialog === "accept", responded_by: dialog === "accept" ? text || null : null, reason: dialog === "reject" ? text : null }, "Response recorded")}>Save</Button></>}>
        <Field label={dialog === "accept" ? "Accepted by (name / channel)" : "Reason"}><Input value={text} onChange={(e) => setText(e.target.value)} /></Field>
      </Dialog>
      <ConfirmDialog open={dialog === "cancel"} onClose={() => setDialog(null)} danger title="Cancel quotation?" confirmLabel="Cancel quotation" onConfirm={() => act("cancel", { reason: text || "Cancelled by staff" }, "Quotation cancelled")}>
        <div className="mt-3"><Field label="Reason"><Input value={text} onChange={(e) => setText(e.target.value)} /></Field></div>
      </ConfirmDialog>
    </>
  );
}

function Revisions({ id }: { id: string }) {
  const { data } = useApi<{ revision: number; created_at: string; reason: string | null; snapshot: { total: string; currency: string; chargeable_weight_kg: string; status: string } }[]>(`/quotations/${id}/revisions`);
  if (!data) return <Spinner />;
  return (
    <Card bodyClassName="p-0"><table className="w-full text-sm"><thead><tr className="bg-surface-2 text-left text-xs text-muted"><th className="px-3 py-2">Revision</th><th className="px-3 py-2">When</th><th className="px-3 py-2">Reason</th><th className="px-3 py-2">Chargeable</th><th className="px-3 py-2 text-right">Total</th></tr></thead>
      <tbody>{data.map((r) => <tr key={r.revision} className="border-t border-border"><td className="px-3 py-2">{r.revision}</td><td className="px-3 py-2">{dateTime(r.created_at)}</td><td className="px-3 py-2">{r.reason}</td>
        <td className="tabular px-3 py-2">{r.snapshot.chargeable_weight_kg} kg</td><td className="tabular px-3 py-2 text-right">{money(r.snapshot.total, r.snapshot.currency)}</td></tr>)}</tbody></table></Card>
  );
}

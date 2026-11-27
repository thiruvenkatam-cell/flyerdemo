"use client";

import { Download } from "lucide-react";
import Link from "next/link";
import { use, useState } from "react";
import { BookingForm, bookingPayload, type BookingValues } from "@/components/booking-form";
import { apiErrors } from "@/components/form-helpers";
import { type PartyValue } from "@/components/pickers";
import { Alert, Button, Card, Checkbox, ConfirmDialog, ErrorBox, Field, Input, KV, LinkButton, PageHeader, Spinner, StatusBadge, Tabs, useToast } from "@/components/ui";
import { api, downloadUrl } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { dateTime, money } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useReference } from "@/lib/reference";

type Party = { name: string; company: string | null; email: string | null; phone: string | null; address: { line1: string; line2: string | null; city: string; state: string | null; postal_code: string | null; country_code: string } };
type B = { id: string; reference: string; customer_id: string; customer_name: string; quotation_id: string | null; status: string; source: string; sender: Party; consignee: Party; service_id: string;
  shipping_term_id: string | null; duties_payer: string | null; taxes_payer: string | null; freight_payer: string; contents_description: string; declared_value: string; declared_currency: string;
  package_count: number; actual_weight_kg: string; preferred_pickup_date: string | null; pickup_instructions: string | null; delivery_instructions: string | null; special_handling: string | null;
  terms_acknowledged_at: string | null; terms_acknowledged_by: string | null; confirmed_at: string | null; cancel_reason: string | null; version: number; created_at: string;
  packages: { quantity: number; length_cm: string; width_cm: string; height_cm: string; weight_kg: string; description: string | null }[]; shipment: { id: string; reference: string; tracking_number: string } | null };

const toParty = (p: Party): PartyValue => ({ name: p.name, company: p.company ?? "", email: p.email ?? "", phone: p.phone ?? "",
  address: { line1: p.address.line1, line2: p.address.line2 ?? "", city: p.address.city, state: p.address.state ?? "", postal_code: p.address.postal_code ?? "", country_code: p.address.country_code } });
const fmtParty = (p: Party) => <>{p.name}{p.company ? ` / ${p.company}` : ""}<br /><span className="text-muted">{p.address.line1}{p.address.line2 ? `, ${p.address.line2}` : ""}, {p.address.city} {p.address.postal_code ?? ""} {p.address.country_code}<br />{p.phone}</span></>;

export default function BookingDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useStaff();
  const { ref } = useReference();
  const toast = useToast();
  const { data: b, error, loading, reload } = useApi<B>(`/bookings/${id}`);
  const [tab, setTab] = useState("summary");
  const [err, setErr] = useState<string | null>(null);
  const [dlg, setDlg] = useState<null | "cancel" | "reject" | "confirm">(null);
  const [reason, setReason] = useState("");
  const [override, setOverride] = useState(false);
  const [busy, setBusy] = useState(false);
  if (error) return <ErrorBox error={error} />;
  if (loading || !b) return <Spinner />;
  const manage = can("bookings.manage");
  const term = ref?.shipping_terms.find((t) => t.id === b.shipping_term_id);
  const svc = ref?.services.find((s) => s.id === b.service_id);

  const act = async (path: string, body: object, msg: string) => {
    setBusy(true); setErr(null);
    try {
      const r = await api<{ warnings?: string[] }>(`/bookings/${id}/${path}`, { body });
      toast("success", msg); (r.warnings || []).forEach((w) => toast("info", w));
    } catch (e) { setErr(apiErrors(e).general); } finally { setBusy(false); setDlg(null); setReason(""); reload(); }
  };

  const initial: BookingValues = {
    customer: { id: b.customer_id, code: "", display_name: b.customer_name, email: null, preferred_currency: b.declared_currency }, quotation_id: b.quotation_id,
    sender: toParty(b.sender), consignee: toParty(b.consignee), service_id: b.service_id, shipping_term_id: b.shipping_term_id ?? "", freight_payer: b.freight_payer,
    contents_description: b.contents_description, declared_value: b.declared_value, declared_currency: b.declared_currency,
    packages: b.packages.map((p) => ({ quantity: p.quantity, length_cm: p.length_cm, width_cm: p.width_cm, height_cm: p.height_cm, weight_kg: p.weight_kg, description: p.description ?? "" })),
    preferred_pickup_date: b.preferred_pickup_date ?? "", pickup_instructions: b.pickup_instructions ?? "", delivery_instructions: b.delivery_instructions ?? "", special_handling: b.special_handling ?? "",
    terms_acknowledged: !!b.terms_acknowledged_at, terms_acknowledged_by: b.terms_acknowledged_by ?? "",
  };
  const amendable = manage && ["draft", "requested", "confirmed"].includes(b.status);

  return (
    <>
      <PageHeader title={b.reference} subtitle={<><Link className="text-brand hover:underline" href={`/app/customers/${b.customer_id}`}>{b.customer_name}</Link> · source: {b.source}</>}
        crumbs={[{ label: "Bookings", href: "/app/bookings" }, { label: b.reference }]}
        actions={<>
          <a href={downloadUrl(`/bookings/${id}/pdf`)} className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border bg-surface px-3 text-sm hover:bg-surface-2"><Download className="h-4 w-4" /> PDF</a>
          {b.shipment && <LinkButton variant="secondary" href={`/app/shipments/${b.shipment.id}`}>Shipment {b.shipment.reference}</LinkButton>}
          {manage && ["draft", "requested"].includes(b.status) && <Button onClick={() => setDlg("confirm")}>Confirm booking</Button>}
          {manage && b.status === "requested" && <Button variant="secondary" onClick={() => setDlg("reject")}>Reject request</Button>}
          {manage && !["cancelled", "rejected"].includes(b.status) && <Button variant="ghost" onClick={() => setDlg("cancel")}>Cancel</Button>}
        </>} />
      {err && <div className="mb-4"><Alert tone="danger">{err}</Alert></div>}
      {b.status === "requested" && <div className="mb-4"><Alert tone="info" title="Customer booking request">Submitted through the customer portal. Review the details, then confirm or reject.</Alert></div>}
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "summary", label: "Summary" }, { id: "amend", label: "Amend", hidden: !amendable }]} />
      {tab === "summary" ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="Parties"><KV items={[["Sender", fmtParty(b.sender)], ["Consignee", fmtParty(b.consignee)]]} /></Card>
          <Card title="Shipment"><KV items={[["Status", <StatusBadge key="s" status={b.status} />], ["Service", svc?.name], ["Shipping term", term ? `${term.code} — ${term.name}` : "Not set"],
            ["Duties / taxes payer", `${b.duties_payer ?? "—"} / ${b.taxes_payer ?? "—"}`], ["Freight payer", b.freight_payer], ["Contents", b.contents_description],
            ["Declared value", money(b.declared_value, b.declared_currency)], ["Pieces / weight", `${b.package_count} pcs / ${b.actual_weight_kg} kg`],
            ["Preferred pickup", b.preferred_pickup_date], ["Terms acknowledged", b.terms_acknowledged_at ? `${b.terms_acknowledged_by} · ${dateTime(b.terms_acknowledged_at)}` : "Not yet"],
            ["Confirmed", dateTime(b.confirmed_at)], ["Cancellation / rejection reason", b.cancel_reason]]} /></Card>
          <Card title="Packages" bodyClassName="p-0"><table className="w-full text-sm"><tbody>{b.packages.map((p, i) => <tr key={i} className="border-t border-border first:border-0"><td className="px-3 py-2">{p.quantity} ×</td>
            <td className="tabular px-3 py-2">{p.length_cm}×{p.width_cm}×{p.height_cm} cm</td><td className="tabular px-3 py-2">{p.weight_kg} kg</td><td className="px-3 py-2 text-muted">{p.description}</td></tr>)}</tbody></table></Card>
          <Card title="Instructions"><KV cols={1} items={[["Pickup", b.pickup_instructions], ["Delivery", b.delivery_instructions], ["Special handling", b.special_handling]]} /></Card>
        </div>
      ) : (
        <>
          <Alert tone="info">Amendments are recorded in the audit history. Once the shipment is collected, amend the shipment record instead.</Alert>
          <div className="mt-4"><AmendForm b={b} initial={initial} onDone={() => { setTab("summary"); reload(); }} /></div>
        </>
      )}
      <ConfirmDialog open={dlg === "confirm"} onClose={() => setDlg(null)} loading={busy} title="Confirm booking?" confirmLabel="Confirm & create shipment"
        message="This validates the booking and creates the operational shipment with a tracking number. The customer is notified." onConfirm={() => act("confirm", { override_credit: override }, "Booking confirmed")}>
        {can("credit.manage") && <div className="mt-3"><Checkbox label="Override credit hold / limit (finance)" checked={override} onChange={(e) => setOverride(e.target.checked)} /></div>}
      </ConfirmDialog>
      <ConfirmDialog open={dlg === "cancel" || dlg === "reject"} onClose={() => setDlg(null)} danger loading={busy} title={dlg === "cancel" ? "Cancel booking?" : "Reject booking request?"}
        confirmLabel={dlg === "cancel" ? "Cancel booking" : "Reject request"} onConfirm={() => reason.trim().length >= 3 ? act(dlg!, { reason }, dlg === "cancel" ? "Booking cancelled" : "Request rejected") : setErr("Enter a reason (3+ characters)")}>
        <div className="mt-3"><Field label="Reason" required><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field></div>
      </ConfirmDialog>
    </>
  );
}

function AmendForm({ b, initial, onDone }: { b: B; initial: BookingValues; onDone: () => void }) {
  const toast = useToast();
  const [reason, setReason] = useState("");
  return (
    <>
      <div className="mb-4 max-w-md"><Field label="Reason for amendment" required><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field></div>
      <BookingForm initial={initial} lockCustomer onSubmit={async (v) => {
        if (reason.trim().length < 3) throw new Error("Enter a reason for the amendment");
        const p = bookingPayload(v);
        const body: Record<string, unknown> = { version: b.version, reason, sender: p.sender, consignee: p.consignee, shipping_term_id: p.shipping_term_id, freight_payer: p.freight_payer,
          contents_description: p.contents_description, declared_value: p.declared_value, declared_currency: p.declared_currency, packages: p.packages, preferred_pickup_date: p.preferred_pickup_date,
          pickup_instructions: p.pickup_instructions, delivery_instructions: p.delivery_instructions, special_handling: p.special_handling,
          terms_acknowledged: p.terms_acknowledged && !b.terms_acknowledged_at ? true : undefined, terms_acknowledged_by: p.terms_acknowledged_by };
        if (!b.quotation_id) body.service_id = p.service_id;
        await api(`/bookings/${b.id}`, { method: "PATCH", body });
        toast("success", "Booking amended");
        onDone();
      }} />
    </>
  );
}

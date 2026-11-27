"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { CurrencySelect, emptyParty, PackagesEditor, packagesValid, PartyFields, partyPayload, type Pkg } from "@/components/pickers";
import { Alert, Button, Card, Checkbox, Field, Input, PageHeader, Select, Textarea, useToast } from "@/components/ui";
import { api, newIdempotencyKey } from "@/lib/api";
import { usePortal } from "@/lib/auth";
import { useReference } from "@/lib/reference";

export default function Book() {
  const { user } = usePortal();
  const { ref } = useReference();
  const router = useRouter();
  const toast = useToast();
  const idem = useRef(newIdempotencyKey());
  const accounts = (user?.accounts || []).filter((a) => a.can_book);
  const [customerId, setCustomerId] = useState(accounts[0]?.customer_id ?? "");
  const [sender, setSender] = useState(emptyParty("IN"));
  const [consignee, setConsignee] = useState(emptyParty(""));
  const [pk, setPk] = useState<Pkg[]>([{ quantity: 1, length_cm: "", width_cm: "", height_cm: "", weight_kg: "" }]);
  const [v, setV] = useState({ service_id: "", shipping_term_id: "", contents_description: "", declared_value: "", declared_currency: "INR", preferred_pickup_date: "", pickup_instructions: "", delivery_instructions: "", terms: false });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const term = ref?.shipping_terms.find((t) => t.id === v.shipping_term_id);
  const bookingTerms = (ref as unknown as { booking_terms?: string } | null)?.booking_terms;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const pkErr = packagesValid(pk);
    if (!sender.name || !sender.address.line1 || !sender.address.city || !consignee.name || !consignee.address.line1 || !consignee.address.city || !consignee.address.country_code) { setErr("Complete sender and consignee details"); return; }
    if (!v.service_id) { setErr("Choose a service"); return; }
    if (pkErr) { setErr(pkErr); return; }
    if (!/^\d+(\.\d{1,2})?$/.test(v.declared_value)) { setErr("Enter the declared value of the contents"); return; }
    if (!v.terms) { setErr("Please accept the shipping terms"); return; }
    setBusy(true); setErr(null);
    try {
      const r = await api<{ reference: string; message: string }>("/portal/bookings", { headers: { "Idempotency-Key": idem.current }, body: {
        customer_id: customerId, sender: partyPayload(sender), consignee: partyPayload(consignee), service_id: v.service_id, shipping_term_id: v.shipping_term_id || null,
        contents_description: v.contents_description, declared_value: v.declared_value, declared_currency: v.declared_currency, preferred_pickup_date: v.preferred_pickup_date || null,
        pickup_instructions: v.pickup_instructions || null, delivery_instructions: v.delivery_instructions || null, terms_acknowledged: true,
        packages: pk.map((p) => ({ quantity: p.quantity, length_cm: p.length_cm, width_cm: p.width_cm, height_cm: p.height_cm, weight_kg: p.weight_kg })) } });
      toast("success", `${r.reference}: ${r.message}`);
      router.push("/portal/book/requests");
    } catch (x) { setErr(apiErrors(x).general); } finally { setBusy(false); }
  };

  if (!accounts.length) return <Alert tone="info">Your access does not include booking. Contact your account manager.</Alert>;
  return (
    <>
      <PageHeader title="Request a booking" subtitle="Our operations team reviews every request and confirms it with a tracking number." actions={<a className="text-sm text-brand hover:underline" href="/portal/book/requests">My requests</a>} />
      <form onSubmit={submit} noValidate className="grid gap-4">
        {err && <Alert tone="danger">{err}</Alert>}
        {accounts.length > 1 && <Card><Field label="Account"><Select value={customerId} onChange={(e) => setCustomerId(e.target.value)}>{accounts.map((a) => <option key={a.customer_id} value={a.customer_id}>{a.name}</option>)}</Select></Field></Card>}
        <div className="grid gap-4 lg:grid-cols-2"><PartyFields title="Sender (pickup address)" value={sender} onChange={setSender} /><PartyFields title="Receiver" value={consignee} onChange={setConsignee} /></div>
        <Card title="What are you sending?">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Service" required><Select value={v.service_id} onChange={(e) => setV({ ...v, service_id: e.target.value })}><option value="">Choose…</option>{ref?.services.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
            <Field label="Duties & taxes terms" hint={term?.customer_wording}><Select value={v.shipping_term_id} onChange={(e) => setV({ ...v, shipping_term_id: e.target.value })}><option value="">Not sure — please advise</option>{ref?.shipping_terms.map((t) => <option key={t.id} value={t.id}>{t.code} — {t.name}</option>)}</Select></Field>
            <Field label="Contents description" required className="sm:col-span-2"><Input value={v.contents_description} onChange={(e) => setV({ ...v, contents_description: e.target.value })} placeholder="e.g. Used kitchen appliances" /></Field>
            <Field label="Declared value" required><Input inputMode="decimal" value={v.declared_value} onChange={(e) => setV({ ...v, declared_value: e.target.value })} /></Field>
            <Field label="Currency"><CurrencySelect value={v.declared_currency} onChange={(x) => setV({ ...v, declared_currency: x })} /></Field>
            <Field label="Preferred pickup date"><Input type="date" value={v.preferred_pickup_date} onChange={(e) => setV({ ...v, preferred_pickup_date: e.target.value })} /></Field>
          </div>
          <div className="mt-4"><p className="mb-2 text-sm font-medium">Packages</p><PackagesEditor value={pk} onChange={setPk} /></div>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <Field label="Pickup instructions"><Textarea value={v.pickup_instructions} onChange={(e) => setV({ ...v, pickup_instructions: e.target.value })} /></Field>
            <Field label="Delivery instructions"><Textarea value={v.delivery_instructions} onChange={(e) => setV({ ...v, delivery_instructions: e.target.value })} /></Field>
          </div>
        </Card>
        <Card title="Terms">
          {bookingTerms ? <p className="mb-3 whitespace-pre-wrap text-sm text-muted">{bookingTerms}</p> : <p className="mb-3 text-sm text-muted">Shipping is subject to Flyer Worldwide Express terms of carriage. Destination duties and taxes are payable as per the selected terms unless agreed otherwise in writing.</p>}
          <Checkbox label="I confirm the contents and declared value are accurate and accept the shipping terms, including responsibility for duties and taxes." checked={v.terms} onChange={(e) => setV({ ...v, terms: e.target.checked })} />
        </Card>
        <div><Button type="submit" loading={busy}>Submit booking request</Button></div>
      </form>
    </>
  );
}

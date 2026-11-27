"use client";

import { useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { CurrencySelect, CustomerPicker, emptyParty, PackagesEditor, packagesValid, PartyFields, partyPayload, type Customer, type PartyValue, type Pkg } from "@/components/pickers";
import { Alert, Button, Card, Checkbox, Field, Input, Select, Textarea } from "@/components/ui";
import { useReference } from "@/lib/reference";

export type BookingValues = {
  customer: Customer | null; quotation_id: string | null; sender: PartyValue; consignee: PartyValue; service_id: string; shipping_term_id: string; freight_payer: string;
  contents_description: string; declared_value: string; declared_currency: string; packages: Pkg[]; preferred_pickup_date: string; pickup_instructions: string;
  delivery_instructions: string; special_handling: string; terms_acknowledged: boolean; terms_acknowledged_by: string;
};

export const emptyBooking = (): BookingValues => ({
  customer: null, quotation_id: null, sender: emptyParty("IN"), consignee: emptyParty(""), service_id: "", shipping_term_id: "", freight_payer: "shipper", contents_description: "",
  declared_value: "", declared_currency: "INR", packages: [{ quantity: 1, length_cm: "", width_cm: "", height_cm: "", weight_kg: "" }], preferred_pickup_date: "", pickup_instructions: "",
  delivery_instructions: "", special_handling: "", terms_acknowledged: false, terms_acknowledged_by: "",
});

export function bookingPayload(v: BookingValues) {
  const n = (s: string) => (s.trim() ? s.trim() : null);
  return {
    customer_id: v.customer?.id, quotation_id: v.quotation_id, sender: partyPayload(v.sender), consignee: partyPayload(v.consignee), service_id: v.service_id,
    shipping_term_id: v.shipping_term_id || null, freight_payer: v.freight_payer, contents_description: v.contents_description.trim(), declared_value: v.declared_value,
    declared_currency: v.declared_currency, packages: v.packages.map((p) => ({ quantity: p.quantity, length_cm: p.length_cm, width_cm: p.width_cm, height_cm: p.height_cm, weight_kg: p.weight_kg, description: p.description || null })),
    preferred_pickup_date: v.preferred_pickup_date || null, pickup_instructions: n(v.pickup_instructions), delivery_instructions: n(v.delivery_instructions), special_handling: n(v.special_handling),
    terms_acknowledged: v.terms_acknowledged, terms_acknowledged_by: n(v.terms_acknowledged_by),
  };
}

function validate(v: BookingValues): Record<string, string> {
  const e: Record<string, string> = {};
  if (!v.customer) e.customer = "Select a customer";
  for (const [k, p] of [["sender", v.sender], ["consignee", v.consignee]] as const) {
    if (!p.name.trim()) e[`${k}.name`] = "Required";
    if (!p.address.line1.trim()) e[`${k}.line1`] = "Required";
    if (!p.address.city.trim()) e[`${k}.city`] = "Required";
    if (!p.address.country_code) e[`${k}.country_code`] = "Required";
  }
  if (!v.service_id) e.service_id = "Select a service";
  if (v.contents_description.trim().length < 3) e.contents_description = "Describe the contents";
  if (!/^\d+(\.\d{1,2})?$/.test(v.declared_value)) e.declared_value = "Enter the declared value";
  const pk = packagesValid(v.packages);
  if (pk) e.packages = pk;
  if (v.sender.address.country_code && v.consignee.address.country_code && v.sender.address.country_code !== v.consignee.address.country_code && !v.shipping_term_id) e.shipping_term_id = "International shipments need a shipping term";
  return e;
}

const sub = (e: Record<string, string>, prefix: string) => Object.fromEntries(Object.entries(e).filter(([k]) => k.startsWith(prefix + ".")).map(([k, x]) => [k.slice(prefix.length + 1), x]));

export function BookingForm({ initial, onSubmit, lockCustomer, allowConfirm }: { initial: BookingValues; onSubmit: (v: BookingValues, confirm: boolean) => Promise<void>; lockCustomer?: boolean; allowConfirm?: boolean }) {
  const { ref } = useReference();
  const [v, setV] = useState(initial);
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = <K extends keyof BookingValues>(k: K, x: BookingValues[K]) => setV((p) => ({ ...p, [k]: x }));
  const term = ref?.shipping_terms.find((t) => t.id === v.shipping_term_id);

  const submit = async (confirm: boolean) => {
    const e = validate(v);
    if (confirm && !v.terms_acknowledged) e.terms_acknowledged = "The customer must acknowledge the terms before confirmation";
    setErrs(e);
    if (Object.keys(e).length) { setErr("Please fix the highlighted fields."); return; }
    setBusy(true); setErr(null);
    try { await onSubmit(v, confirm); } catch (x) { setErr(apiErrors(x).general); } finally { setBusy(false); }
  };

  return (
    <form noValidate onSubmit={(e) => { e.preventDefault(); submit(false); }} className="grid max-w-5xl gap-4">
      {err && <Alert tone="danger">{err}</Alert>}
      <Card title="Customer">
        {lockCustomer ? <p className="text-sm"><b>{v.customer?.display_name}</b> {v.quotation_id && <span className="text-muted">· from accepted quotation</span>}</p> :
          <CustomerPicker required value={v.customer} onChange={(c) => set("customer", c)} error={errs.customer} />}
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <PartyFields title="Sender (pickup)" value={v.sender} onChange={(p) => set("sender", p)} errors={sub(errs, "sender")} />
        <PartyFields title="Consignee (delivery)" value={v.consignee} onChange={(p) => set("consignee", p)} errors={sub(errs, "consignee")} />
      </div>
      <Card title="Shipment">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Service" required error={errs.service_id}><Select value={v.service_id} onChange={(e) => set("service_id", e.target.value)} disabled={!!v.quotation_id}><option value="">Select…</option>
            {ref?.services.filter((s) => s.is_active).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
          <Field label="Shipping term" error={errs.shipping_term_id} hint={term ? `Duties: ${term.duties_payer} · Taxes: ${term.taxes_payer}` : undefined}>
            <Select value={v.shipping_term_id} onChange={(e) => set("shipping_term_id", e.target.value)}><option value="">Not set</option>
              {ref?.shipping_terms.filter((t) => t.is_active).map((t) => <option key={t.id} value={t.id}>{t.code} — {t.name}</option>)}</Select></Field>
          <Field label="Freight paid by"><Select value={v.freight_payer} onChange={(e) => set("freight_payer", e.target.value)}><option value="shipper">Shipper</option><option value="consignee">Consignee</option><option value="third_party">Third party</option></Select></Field>
          <Field label="Preferred pickup date"><Input type="date" value={v.preferred_pickup_date} onChange={(e) => set("preferred_pickup_date", e.target.value)} /></Field>
          <Field label="Description of contents" required className="sm:col-span-2" error={errs.contents_description}><Input value={v.contents_description} onChange={(e) => set("contents_description", e.target.value)} placeholder="e.g. Used household appliances: mixer grinder, rice cooker" /></Field>
          <Field label="Declared value" required error={errs.declared_value}><Input inputMode="decimal" value={v.declared_value} onChange={(e) => set("declared_value", e.target.value)} /></Field>
          <Field label="Declared currency"><CurrencySelect value={v.declared_currency} onChange={(x) => set("declared_currency", x)} /></Field>
        </div>
        <div className="mt-4"><p className="mb-2 text-sm font-medium">Packages</p><PackagesEditor value={v.packages} onChange={(p) => set("packages", p)} errors={errs.packages} /></div>
      </Card>
      <Card title="Instructions">
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Pickup instructions"><Textarea value={v.pickup_instructions} onChange={(e) => set("pickup_instructions", e.target.value)} /></Field>
          <Field label="Delivery instructions"><Textarea value={v.delivery_instructions} onChange={(e) => set("delivery_instructions", e.target.value)} /></Field>
          <Field label="Special handling"><Textarea value={v.special_handling} onChange={(e) => set("special_handling", e.target.value)} placeholder="Fragile, keep upright…" /></Field>
        </div>
      </Card>
      <Card title="Terms acknowledgement">
        {term?.customer_wording && <p className="mb-2 text-sm text-muted">{term.customer_wording}</p>}
        <div className="grid gap-2 sm:grid-cols-2">
          <Checkbox label="Customer has acknowledged the shipping terms, duties/taxes responsibility and declared contents" checked={v.terms_acknowledged} onChange={(e) => set("terms_acknowledged", e.target.checked)} />
          <Field label="Acknowledged by (name)"><Input value={v.terms_acknowledged_by} onChange={(e) => set("terms_acknowledged_by", e.target.value)} /></Field>
        </div>
        {errs.terms_acknowledged && <p className="mt-1 text-xs text-danger">{errs.terms_acknowledged}</p>}
      </Card>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="secondary" loading={busy}>Save as draft</Button>
        {allowConfirm && <Button type="button" loading={busy} onClick={() => submit(true)}>Confirm booking &amp; create shipment</Button>}
      </div>
    </form>
  );
}

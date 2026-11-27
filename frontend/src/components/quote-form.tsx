"use client";

import { Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { CountrySelect, CurrencySelect, CustomerPicker, emptyPkg, PackagesEditor, packagesValid, type Customer, type Pkg } from "@/components/pickers";
import { Alert, Badge, Button, Card, Field, Input, Select, Spinner, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { money } from "@/lib/format";
import { useDebounced } from "@/lib/hooks";
import { useReference } from "@/lib/reference";

export type QuoteValues = {
  customer: Customer | null; lead_id: string | null; origin_country: string; origin_city: string; origin_postal_code: string; destination_country: string; destination_city: string;
  destination_postal_code: string; service_id: string; shipping_term_id: string; currency: string; shipment_type: string; contents_description: string; packages: Pkg[];
  extra_charges: { description: string; amount: string; kind: string; taxable: boolean }[]; discount_amount: string; discount_reason: string; manual: boolean; manual_base_charge: string;
  tax_rate_percent: string; exclusions: string; conditions: string; customer_notes: string; internal_notes: string; valid_until: string;
};

type Calc = { currency: string; actual_weight_kg: string; volumetric_weight_kg: string; chargeable_weight_kg: string; volumetric_divisor: number; base_charge: string; surcharge_total: string;
  discount_amount: string; subtotal: string; tax_rate_percent: string; tax_total: string; total: string; transit_days_min: number | null; transit_days_max: number | null;
  lines: { kind: string; description: string; amount: string }[]; requires_approval: boolean; internal_cost_estimate?: string | null; breakdown: { base: { source: string; rate_card?: string; slab?: string } } };

export function quotePayload(v: QuoteValues) {
  const n = (s: string) => (s.trim() ? s.trim() : null);
  return {
    customer_id: v.customer?.id, lead_id: v.lead_id, origin_country: v.origin_country, origin_city: n(v.origin_city), origin_postal_code: n(v.origin_postal_code),
    destination_country: v.destination_country, destination_city: n(v.destination_city), destination_postal_code: n(v.destination_postal_code), service_id: v.service_id,
    shipping_term_id: v.shipping_term_id || null, currency: v.manual ? v.currency : null, shipment_type: v.shipment_type, contents_description: n(v.contents_description),
    packages: v.packages.map((p) => ({ quantity: p.quantity, length_cm: p.length_cm, width_cm: p.width_cm, height_cm: p.height_cm, weight_kg: p.weight_kg })),
    extra_charges: v.extra_charges.filter((e) => e.description.trim() && e.amount).map((e) => ({ ...e, amount: e.amount })),
    discount_amount: v.discount_amount || "0", discount_reason: n(v.discount_reason), manual_base_charge: v.manual ? v.manual_base_charge || null : null,
    tax_rate_percent: v.tax_rate_percent === "" ? null : v.tax_rate_percent, exclusions: n(v.exclusions), conditions: n(v.conditions), customer_notes: n(v.customer_notes),
    internal_notes: n(v.internal_notes), valid_until: v.valid_until || null,
  };
}

export function QuoteForm({ initial, submitLabel, onSubmit, lockCustomer }: { initial: QuoteValues; submitLabel: string; onSubmit: (v: QuoteValues) => Promise<void>; lockCustomer?: boolean }) {
  const { ref } = useReference();
  const { can } = useStaff();
  const [v, setV] = useState<QuoteValues>(initial);
  const [calc, setCalc] = useState<Calc | null>(null);
  const [calcErr, setCalcErr] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = <K extends keyof QuoteValues>(k: K, x: QuoteValues[K]) => setV((p) => ({ ...p, [k]: x }));
  const pkgErr = packagesValid(v.packages);
  const ready = v.origin_country && v.destination_country && v.service_id && !pkgErr && (!v.manual || v.manual_base_charge);
  // Debounce readiness and payload together so a stale payload is never sent with a fresh "ready" flag.
  const debounced = useDebounced(JSON.stringify({ ready: !!ready, body: quotePayload(v) }), 500);

  useEffect(() => {
    const { ready: r, body } = JSON.parse(debounced);
    if (!r) { setCalc(null); setCalcErr(null); return; }
    let cancelled = false;
    api<Calc>("/quotations/calculate", { body })
      .then((c) => { if (!cancelled) { setCalc(c); setCalcErr(null); } })
      .catch((e) => { if (!cancelled) { setCalc(null); setCalcErr(apiErrors(e).general); } });
    return () => { cancelled = true; };
  }, [debounced]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!v.customer) { setErr("Select a customer"); return; }
    if (pkgErr) { setErr(pkgErr); return; }
    if (Number(v.discount_amount || 0) > 0 && !v.discount_reason.trim()) { setErr("A discount reason is required"); return; }
    setBusy(true); setErr(null);
    try { await onSubmit(v); } catch (x) { setErr(apiErrors(x).general); } finally { setBusy(false); }
  };

  return (
    <form onSubmit={submit} noValidate className="grid gap-4 lg:grid-cols-3">
      <div className="grid content-start gap-4 lg:col-span-2">
        {err && <Alert tone="danger">{err}</Alert>}
        <Card title="Customer & route">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="sm:col-span-2">{lockCustomer ? <p className="text-sm"><b>{v.customer?.display_name}</b> <span className="text-muted">{v.customer?.code}</span></p> :
              <CustomerPicker required value={v.customer} onChange={(c) => set("customer", c)} />}</div>
            <Field label="Origin country" required><CountrySelect value={v.origin_country} onChange={(x) => set("origin_country", x)} /></Field>
            <div className="grid grid-cols-2 gap-2"><Field label="Origin city"><Input value={v.origin_city} onChange={(e) => set("origin_city", e.target.value)} /></Field>
              <Field label="Postal code"><Input value={v.origin_postal_code} onChange={(e) => set("origin_postal_code", e.target.value)} /></Field></div>
            <Field label="Destination country" required><CountrySelect value={v.destination_country} onChange={(x) => set("destination_country", x)} /></Field>
            <div className="grid grid-cols-2 gap-2"><Field label="Destination city"><Input value={v.destination_city} onChange={(e) => set("destination_city", e.target.value)} /></Field>
              <Field label="Postal code" hint="Used for remote-area rules"><Input value={v.destination_postal_code} onChange={(e) => set("destination_postal_code", e.target.value)} /></Field></div>
          </div>
        </Card>
        <Card title="Service & shipment">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Service" required><Select value={v.service_id} onChange={(e) => set("service_id", e.target.value)}><option value="">Select…</option>
              {ref?.services.filter((s) => s.is_active).map((s) => <option key={s.id} value={s.id}>{s.name} (divisor {s.volumetric_divisor})</option>)}</Select></Field>
            <Field label="Shipping term"><Select value={v.shipping_term_id} onChange={(e) => set("shipping_term_id", e.target.value)}><option value="">Not set</option>
              {ref?.shipping_terms.filter((t) => t.is_active).map((t) => <option key={t.id} value={t.id}>{t.code} — {t.name} (duties: {t.duties_payer})</option>)}</Select></Field>
            <Field label="Shipment type"><Select value={v.shipment_type} onChange={(e) => set("shipment_type", e.target.value)}><option value="parcel">Parcel</option><option value="document">Document</option><option value="freight">Freight</option></Select></Field>
            <Field label="Contents"><Input value={v.contents_description} onChange={(e) => set("contents_description", e.target.value)} /></Field>
          </div>
          <div className="mt-4"><p className="mb-2 text-sm font-medium">Packages</p><PackagesEditor value={v.packages} onChange={(p) => set("packages", p)} errors={pkgErr && v.packages.some((p) => p.weight_kg) ? pkgErr : undefined} /></div>
        </Card>
        <Card title="Pricing adjustments">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={v.manual} onChange={(e) => set("manual", e.target.checked)} /> Enter base freight manually (no rate card applies)</label>
            {v.manual && <><Field label="Manual base charge" required><Input inputMode="decimal" value={v.manual_base_charge} onChange={(e) => set("manual_base_charge", e.target.value)} /></Field>
              <Field label="Currency"><CurrencySelect value={v.currency} onChange={(x) => set("currency", x)} /></Field></>}
            <div className="sm:col-span-2">
              <p className="mb-1 text-sm font-medium">Additional charges</p>
              {v.extra_charges.map((c, i) => (
                <div key={i} className="mb-2 grid grid-cols-[1fr_120px_110px_36px] gap-2">
                  <Input aria-label="Charge description" placeholder="e.g. Packing / handling" value={c.description} onChange={(e) => set("extra_charges", v.extra_charges.map((x, j) => (j === i ? { ...x, description: e.target.value } : x)))} />
                  <Input aria-label="Charge amount" inputMode="decimal" placeholder="Amount" value={c.amount} onChange={(e) => set("extra_charges", v.extra_charges.map((x, j) => (j === i ? { ...x, amount: e.target.value } : x)))} />
                  <Select aria-label="Charge kind" value={c.kind} onChange={(e) => set("extra_charges", v.extra_charges.map((x, j) => (j === i ? { ...x, kind: e.target.value } : x)))}><option value="handling">Handling</option><option value="surcharge">Surcharge</option><option value="other">Other</option></Select>
                  <Button type="button" variant="ghost" size="sm" aria-label="Remove charge" onClick={() => set("extra_charges", v.extra_charges.filter((_, j) => j !== i))}><Trash2 className="h-4 w-4" /></Button>
                </div>
              ))}
              <Button type="button" size="sm" variant="secondary" onClick={() => set("extra_charges", [...v.extra_charges, { description: "", amount: "", kind: "handling", taxable: true }])}><Plus className="h-4 w-4" /> Add charge</Button>
            </div>
            <Field label="Discount amount"><Input inputMode="decimal" value={v.discount_amount} onChange={(e) => set("discount_amount", e.target.value)} /></Field>
            <Field label="Discount reason"><Input value={v.discount_reason} onChange={(e) => set("discount_reason", e.target.value)} /></Field>
            <Field label="Tax rate %" hint="Blank = company default"><Input inputMode="decimal" value={v.tax_rate_percent} onChange={(e) => set("tax_rate_percent", e.target.value)} /></Field>
            <Field label="Valid until" hint="Blank = default validity"><Input type="date" value={v.valid_until} onChange={(e) => set("valid_until", e.target.value)} /></Field>
          </div>
        </Card>
        <Card title="Terms shown to customer">
          <div className="grid gap-3">
            <Field label="Exclusions"><Textarea value={v.exclusions} onChange={(e) => set("exclusions", e.target.value)} placeholder="e.g. Destination duties and taxes, storage, re-delivery" /></Field>
            <Field label="Conditions"><Textarea value={v.conditions} onChange={(e) => set("conditions", e.target.value)} /></Field>
            <Field label="Notes to customer"><Textarea value={v.customer_notes} onChange={(e) => set("customer_notes", e.target.value)} /></Field>
            <Field label="Internal notes" hint="Never shown to the customer"><Textarea value={v.internal_notes} onChange={(e) => set("internal_notes", e.target.value)} /></Field>
          </div>
        </Card>
      </div>
      <div className="lg:sticky lg:top-16 lg:self-start">
        <Card title="Price">
          {!ready ? <p className="text-sm text-muted">Fill route, service and package details to calculate.</p> : calcErr ? <Alert tone="warning">{calcErr}</Alert> : !calc ? <Spinner label="Calculating" /> : (
            <div className="grid gap-3 text-sm">
              <div className="grid grid-cols-3 gap-2 rounded-md bg-surface-2 p-2 text-center text-xs">
                <div><div className="text-muted">Actual</div><div className="tabular font-medium">{calc.actual_weight_kg} kg</div></div>
                <div><div className="text-muted">Volumetric ÷{calc.volumetric_divisor}</div><div className="tabular font-medium">{calc.volumetric_weight_kg} kg</div></div>
                <div><div className="text-muted">Chargeable</div><div className="tabular font-semibold text-brand">{calc.chargeable_weight_kg} kg</div></div>
              </div>
              <ul className="grid gap-1">{calc.lines.map((l, i) => <li key={i} className="flex justify-between gap-2"><span className="text-muted">{l.description}</span><span className="tabular">{money(l.amount, calc.currency)}</span></li>)}
                {Number(calc.discount_amount) > 0 && <li className="flex justify-between"><span className="text-muted">Discount</span><span className="tabular">−{money(calc.discount_amount, calc.currency)}</span></li>}
                <li className="flex justify-between border-t border-border pt-1"><span>Subtotal</span><span className="tabular">{money(calc.subtotal, calc.currency)}</span></li>
                <li className="flex justify-between"><span className="text-muted">Tax {calc.tax_rate_percent}%</span><span className="tabular">{money(calc.tax_total, calc.currency)}</span></li>
                <li className="flex justify-between text-base font-semibold"><span>Total</span><span className="tabular">{money(calc.total, calc.currency)}</span></li></ul>
              <p className="text-xs text-muted">Source: {calc.breakdown.base.source === "manual" ? "manual base charge" : `${calc.breakdown.base.rate_card} · slab ${calc.breakdown.base.slab}`}.
                Transit estimate {calc.transit_days_min ?? "?"}–{calc.transit_days_max ?? "?"} business days (not guaranteed). Not a confirmed carrier rate.</p>
              {can("quotations.view_margin") && calc.internal_cost_estimate && <p className="text-xs">Internal cost estimate {money(calc.internal_cost_estimate, calc.currency)} · margin <b>{money(String(Number(calc.subtotal) - Number(calc.internal_cost_estimate)), calc.currency)}</b></p>}
              {calc.requires_approval && <Badge tone="warning">Discount requires manager approval</Badge>}
            </div>
          )}
          <Button type="submit" className="mt-4 w-full" loading={busy} disabled={!ready || !!calcErr || !v.customer}>{submitLabel}</Button>
        </Card>
      </div>
    </form>
  );
}

export const emptyQuote = (): QuoteValues => ({
  customer: null, lead_id: null, origin_country: "IN", origin_city: "", origin_postal_code: "", destination_country: "", destination_city: "", destination_postal_code: "", service_id: "",
  shipping_term_id: "", currency: "INR", shipment_type: "parcel", contents_description: "", packages: [emptyPkg()], extra_charges: [], discount_amount: "", discount_reason: "", manual: false,
  manual_base_charge: "", tax_rate_percent: "", exclusions: "", conditions: "", customer_notes: "", internal_notes: "", valid_until: "",
});

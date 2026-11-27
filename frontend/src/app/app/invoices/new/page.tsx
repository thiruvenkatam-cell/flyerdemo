"use client";

import { Plus, Trash2 } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { CurrencySelect, CustomerPicker, type Customer } from "@/components/pickers";
import { Alert, Button, Card, Field, Input, PageHeader, Select, Tabs, Textarea, useToast } from "@/components/ui";
import { api, type Page as ApiPage } from "@/lib/api";

type Line = { kind: string; description: string; quantity: string; unit_price: string; tax_rate_percent: string; shipment_id?: string | null };
type Ship = { id: string; reference: string; destination: string; status_label: string };

function NewInvoice() {
  const sp = useSearchParams();
  const router = useRouter();
  const toast = useToast();
  const [mode, setMode] = useState(sp.get("shipment") ? "shipments" : "manual");
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [currency, setCurrency] = useState("INR");
  const [lines, setLines] = useState<Line[]>([{ kind: "freight", description: "", quantity: "1", unit_price: "", tax_rate_percent: "0" }]);
  const [notes, setNotes] = useState("");
  const [ships, setShips] = useState<Ship[]>([]);
  const [picked, setPicked] = useState<string[]>(sp.get("shipment") ? [sp.get("shipment")!] : []);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { const c = sp.get("customer"); if (c) api<Customer>(`/customers/${c}`).then((x) => { setCustomer(x); setCurrency(x.preferred_currency); }).catch(() => {}); }, [sp]);
  useEffect(() => { if (customer) api<ApiPage<Ship>>(`/shipments?customer_id=${customer.id}&page_size=100`).then((p) => setShips(p.items)).catch(() => setShips([])); }, [customer]);
  const set = (i: number, k: keyof Line, x: string) => setLines(lines.map((l, j) => (j === i ? { ...l, [k]: x } : l)));
  const subtotal = lines.reduce((s, l) => s + (Number(l.quantity) || 0) * (Number(l.unit_price) || 0), 0);

  const save = async () => {
    if (!customer) { setErr("Select a customer"); return; }
    setBusy(true); setErr(null);
    try {
      const inv = mode === "shipments"
        ? await api<{ id: string }>("/invoices/from-shipments", { body: { customer_id: customer.id, shipment_ids: picked, notes: notes || null } })
        : await api<{ id: string }>("/invoices", { body: { customer_id: customer.id, currency, notes: notes || null, items: lines.map((l) => ({ ...l, shipment_id: l.shipment_id || null })) } });
      toast("success", "Draft invoice created"); router.push(`/app/invoices/${inv.id}`);
    } catch (e) { setErr(apiErrors(e).general); } finally { setBusy(false); }
  };

  return (
    <>
      <PageHeader title="New invoice" crumbs={[{ label: "Invoices", href: "/app/invoices" }, { label: "New" }]} subtitle="Invoices are created as drafts. Issuing assigns the number and due date." />
      <div className="grid max-w-4xl gap-4">
        {err && <Alert tone="danger">{err}</Alert>}
        <Card><CustomerPicker required value={customer} onChange={(c) => { setCustomer(c); if (c) setCurrency(c.preferred_currency); }} /></Card>
        <Tabs value={mode} onChange={setMode} tabs={[{ id: "shipments", label: "From shipments (accepted quotation charges)" }, { id: "manual", label: "Manual lines" }]} />
        {mode === "shipments" ? (
          <Card title="Shipments to invoice">
            {!customer ? <p className="text-sm text-muted">Select a customer.</p> : ships.length === 0 ? <p className="text-sm text-muted">No shipments.</p> : (
              <ul className="grid gap-1 text-sm">{ships.map((s) => <li key={s.id}><label className="flex items-center gap-2"><input type="checkbox" checked={picked.includes(s.id)} onChange={(e) => setPicked(e.target.checked ? [...picked, s.id] : picked.filter((x) => x !== s.id))} />
                <b>{s.reference}</b> {s.destination} <span className="text-muted">({s.status_label})</span></label></li>)}</ul>
            )}
            <p className="mt-2 text-xs text-muted">Lines are copied from each shipment's accepted quotation. Shipments already on a non-void invoice are refused.</p>
          </Card>
        ) : (
          <Card title="Lines">
            <div className="mb-3 max-w-xs"><Field label="Currency"><CurrencySelect value={currency} onChange={setCurrency} /></Field></div>
            <div className="grid gap-2">{lines.map((l, i) => (
              <div key={i} className="grid grid-cols-2 gap-2 sm:grid-cols-[130px_1fr_70px_110px_80px_36px]">
                <Select aria-label="Kind" value={l.kind} onChange={(e) => set(i, "kind", e.target.value)}>{["freight", "handling", "surcharge", "duties_recharge", "discount", "other"].map((k) => <option key={k} value={k}>{k.replace("_", " ")}</option>)}</Select>
                <Input aria-label="Description" placeholder="Description" value={l.description} onChange={(e) => set(i, "description", e.target.value)} />
                <Input aria-label="Quantity" inputMode="decimal" value={l.quantity} onChange={(e) => set(i, "quantity", e.target.value)} />
                <Input aria-label="Unit price" inputMode="decimal" placeholder="Unit price" value={l.unit_price} onChange={(e) => set(i, "unit_price", e.target.value)} />
                <Input aria-label="Tax %" inputMode="decimal" placeholder="Tax %" value={l.tax_rate_percent} onChange={(e) => set(i, "tax_rate_percent", e.target.value)} />
                <Button variant="ghost" size="sm" aria-label="Remove line" disabled={lines.length === 1} onClick={() => setLines(lines.filter((_, j) => j !== i))}><Trash2 className="h-4 w-4" /></Button>
              </div>
            ))}</div>
            <Button className="mt-2" size="sm" variant="secondary" onClick={() => setLines([...lines, { kind: "other", description: "", quantity: "1", unit_price: "", tax_rate_percent: "0" }])}><Plus className="h-4 w-4" /> Add line</Button>
            <p className="mt-3 text-xs text-muted">Indicative subtotal {subtotal.toFixed(2)} {currency}. Final totals and tax are calculated by the server. Duties recharged must be actual assessed amounts, not estimates.</p>
          </Card>
        )}
        <Card><Field label="Notes printed on invoice"><Textarea value={notes} onChange={(e) => setNotes(e.target.value)} /></Field></Card>
        <div><Button onClick={save} loading={busy} disabled={!customer || (mode === "shipments" && picked.length === 0)}>Create draft invoice</Button></div>
      </div>
    </>
  );
}

export default function Page() { return <Suspense><NewInvoice /></Suspense>; }

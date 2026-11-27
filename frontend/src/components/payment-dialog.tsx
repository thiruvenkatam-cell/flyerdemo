"use client";

import { useEffect, useRef, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { CurrencySelect, CustomerPicker, type Customer } from "@/components/pickers";
import { Alert, Button, Dialog, Field, Input, Select, useToast } from "@/components/ui";
import { api, newIdempotencyKey, Page } from "@/lib/api";
import { PAYMENT_METHODS } from "@/lib/constants";
import { humanize, money, todayISO } from "@/lib/format";

type OpenInv = { id: string; number: string; currency: string; balance: string; due_date: string | null };

/** Record a received payment and allocate it to one or more open invoices. Uses an idempotency key against double submission. */
export function PaymentDialog({ open, onClose, onSaved, customer: fixedCustomer, invoice }: { open: boolean; onClose: () => void; onSaved: () => void; customer?: Customer; invoice?: OpenInv }) {
  const toast = useToast();
  const idem = useRef(newIdempotencyKey());
  const [customer, setCustomer] = useState<Customer | null>(fixedCustomer ?? null);
  const [invoices, setInvoices] = useState<OpenInv[]>([]);
  const [alloc, setAlloc] = useState<Record<string, string>>({});
  const [v, setV] = useState({ received_on: todayISO(), amount: invoice?.balance ?? "", currency: invoice?.currency ?? "INR", method: "bank_transfer", external_reference: "", notes: "" });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!open) return;
    idem.current = newIdempotencyKey();
    if (invoice) { setInvoices([invoice]); setAlloc({ [invoice.id]: invoice.balance }); return; }
    if (!customer) { setInvoices([]); return; }
    api<Page<OpenInv>>(`/invoices?customer_id=${customer.id}&status=issued,partially_paid&page_size=100`).then((p) => setInvoices(p.items.filter((i) => Number(i.balance) > 0))).catch(() => setInvoices([]));
  }, [open, customer, invoice]);
  const save = async () => {
    if (!customer) { setErr("Select a customer"); return; }
    setBusy(true); setErr(null);
    try {
      await api("/payments", { headers: { "Idempotency-Key": idem.current }, body: { customer_id: customer.id, ...v, external_reference: v.external_reference || null, notes: v.notes || null,
        allocations: Object.entries(alloc).filter(([, a]) => Number(a) > 0).map(([invoice_id, amount]) => ({ invoice_id, amount })) } });
      toast("success", "Payment recorded"); onSaved();
    } catch (e) { setErr(apiErrors(e).general); } finally { setBusy(false); }
  };
  const allocated = Object.values(alloc).reduce((s, a) => s + (Number(a) || 0), 0);
  return (
    <Dialog open={open} onClose={onClose} title="Record payment received" wide footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={busy} onClick={save}>Save payment</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        {err && <div className="sm:col-span-2"><Alert tone="danger">{err}</Alert></div>}
        <div className="sm:col-span-2">{fixedCustomer ? <p className="text-sm">Customer: <b>{fixedCustomer.display_name}</b></p> : <CustomerPicker required value={customer} onChange={setCustomer} />}</div>
        <Field label="Received on" required><Input type="date" max={todayISO()} value={v.received_on} onChange={(e) => setV({ ...v, received_on: e.target.value })} /></Field>
        <Field label="Method"><Select value={v.method} onChange={(e) => setV({ ...v, method: e.target.value })}>{PAYMENT_METHODS.map((m) => <option key={m} value={m}>{humanize(m)}</option>)}</Select></Field>
        <Field label="Amount" required><Input inputMode="decimal" value={v.amount} onChange={(e) => setV({ ...v, amount: e.target.value })} /></Field>
        <Field label="Currency"><CurrencySelect value={v.currency} onChange={(x) => setV({ ...v, currency: x })} /></Field>
        <Field label="Bank / transaction reference"><Input value={v.external_reference} onChange={(e) => setV({ ...v, external_reference: e.target.value })} /></Field>
        <Field label="Notes"><Input value={v.notes} onChange={(e) => setV({ ...v, notes: e.target.value })} /></Field>
      </div>
      <div className="mt-4">
        <p className="mb-2 text-sm font-medium">Allocate to open invoices</p>
        {invoices.length === 0 ? <p className="text-sm text-muted">{customer ? "No open invoices — the payment will be recorded as unallocated." : "Select a customer first."}</p> : (
          <table className="w-full text-sm"><tbody>{invoices.map((i) => <tr key={i.id} className="border-t border-border"><td className="py-1.5">{i.number}</td><td className="tabular py-1.5">balance {money(i.balance, i.currency)}</td>
            <td className="py-1.5"><Input aria-label={`Allocate to ${i.number}`} inputMode="decimal" className="h-8" value={alloc[i.id] ?? ""} onChange={(e) => setAlloc({ ...alloc, [i.id]: e.target.value })} disabled={i.currency !== v.currency} /></td></tr>)}</tbody></table>
        )}
        <p className="mt-2 text-xs text-muted">Allocated {allocated.toFixed(2)} of {Number(v.amount || 0).toFixed(2)} {v.currency}. Allocations cannot exceed an invoice balance or the payment amount; currencies must match.</p>
      </div>
    </Dialog>
  );
}

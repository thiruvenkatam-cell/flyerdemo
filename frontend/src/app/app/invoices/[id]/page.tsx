"use client";

import { Download } from "lucide-react";
import Link from "next/link";
import { use, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { PaymentDialog } from "@/components/payment-dialog";
import { Alert, Button, Card, ConfirmDialog, Dialog, EmptyState, ErrorBox, Field, Input, KV, PageHeader, Spinner, StatusBadge, useToast } from "@/components/ui";
import { api, downloadUrl } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { date, dateTime, humanize, money } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type Inv = { id: string; number: string | null; customer_id: string; customer_name: string; status: string; display_status: string; currency: string; invoice_date: string | null; due_date: string | null;
  subtotal: string; tax_total: string; total: string; balance: string; amount_paid: string; notes: string | null; issued_at: string | null; voided_at: string | null; void_reason: string | null; version: number;
  last_reminder_at: string | null;
  items: { id: string; shipment_id: string | null; kind: string; description: string; quantity: string; unit_price: string; tax_rate_percent: string; line_total: string }[];
  payments: { payment_id: string; reference: string; amount: string; received_on: string; method: string; voided: boolean }[];
  credit_notes: { number: string; amount: string; reason: string; issued_at: string; status: string }[] };

export default function InvoiceDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useStaff();
  const toast = useToast();
  const { data: i, error, loading, reload } = useApi<Inv>(`/invoices/${id}`);
  const [dlg, setDlg] = useState<null | "issue" | "void" | "credit" | "pay">(null);
  const [v, setV] = useState({ due_date: "", reason: "", amount: "" });
  const [err, setErr] = useState<string | null>(null);
  if (error) return <ErrorBox error={error} />;
  if (loading || !i) return <Spinner />;
  const manage = can("invoices.manage");
  const act = async (path: string, body: object, msg: string) => {
    setErr(null);
    try { await api(`/invoices/${id}/${path}`, { body }); toast("success", msg); } catch (e) { setErr(apiErrors(e).general); } finally { setDlg(null); reload(); }
  };
  return (
    <>
      <PageHeader title={i.number ?? "Draft invoice"} subtitle={<Link className="text-brand hover:underline" href={`/app/customers/${i.customer_id}`}>{i.customer_name}</Link>}
        crumbs={[{ label: "Invoices", href: "/app/invoices" }, { label: i.number ?? "Draft" }]}
        actions={<>
          <StatusBadge status={i.display_status} />
          <a href={downloadUrl(`/invoices/${id}/pdf`)} className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border bg-surface px-3 text-sm hover:bg-surface-2"><Download className="h-4 w-4" /> PDF</a>
          {manage && i.status === "draft" && <Button onClick={() => setDlg("issue")}>Issue invoice</Button>}
          {can("payments.manage") && ["issued", "partially_paid"].includes(i.status) && <Button onClick={() => setDlg("pay")}>Record payment</Button>}
          {manage && ["issued", "partially_paid"].includes(i.status) && Number(i.balance) > 0 && <Button variant="secondary" onClick={() => act("send-reminder", {}, "Reminder queued")}>Send reminder</Button>}
          {can("credit.manage") && ["issued", "partially_paid"].includes(i.status) && <Button variant="secondary" onClick={() => setDlg("credit")}>Credit note</Button>}
          {manage && i.status !== "void" && <Button variant="ghost" onClick={() => setDlg("void")}>Void</Button>}
        </>} />
      {err && <div className="mb-4"><Alert tone="danger">{err}</Alert></div>}
      {i.status === "void" && <div className="mb-4"><Alert tone="danger" title="Void">{i.void_reason}</Alert></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Lines" className="lg:col-span-2" bodyClassName="p-0">
          <table className="w-full text-sm"><thead><tr className="bg-surface-2 text-left text-xs text-muted"><th className="px-3 py-2">Description</th><th className="px-3 py-2">Qty</th><th className="px-3 py-2 text-right">Unit</th><th className="px-3 py-2">Tax</th><th className="px-3 py-2 text-right">Amount</th></tr></thead>
            <tbody>{i.items.map((l) => <tr key={l.id} className="border-t border-border"><td className="px-3 py-2">{l.description}<div className="text-xs text-muted">{humanize(l.kind)}</div></td><td className="tabular px-3 py-2">{l.quantity}</td>
              <td className="tabular px-3 py-2 text-right">{money(l.unit_price)}</td><td className="tabular px-3 py-2">{l.tax_rate_percent}%</td><td className="tabular px-3 py-2 text-right">{money(l.line_total)}</td></tr>)}</tbody></table>
          <div className="grid gap-1 border-t border-border p-3 text-sm">
            <div className="flex justify-between"><span className="text-muted">Subtotal</span><span className="tabular">{money(i.subtotal, i.currency)}</span></div>
            <div className="flex justify-between"><span className="text-muted">Tax</span><span className="tabular">{money(i.tax_total, i.currency)}</span></div>
            <div className="flex justify-between font-semibold"><span>Total</span><span className="tabular">{money(i.total, i.currency)}</span></div>
            <div className="flex justify-between"><span className="text-muted">Paid</span><span className="tabular">{money(i.amount_paid, i.currency)}</span></div>
            <div className="flex justify-between text-base font-semibold"><span>Balance due</span><span className="tabular">{money(i.balance, i.currency)}</span></div>
          </div>
        </Card>
        <div className="grid content-start gap-4">
          <Card title="Details"><KV cols={1} items={[["Invoice date", date(i.invoice_date)], ["Due date", date(i.due_date)], ["Issued", dateTime(i.issued_at)], ["Last reminder", dateTime(i.last_reminder_at)], ["Notes", i.notes]]} /></Card>
          <Card title="Payments">{i.payments.length === 0 ? <EmptyState title="No payments recorded" /> : <ul className="text-sm">{i.payments.map((p) => <li key={p.payment_id} className="flex justify-between py-1"><span>{p.reference} · {date(p.received_on)} {p.voided && <StatusBadge status="void" />}</span><span className="tabular">{money(p.amount, i.currency)}</span></li>)}</ul>}</Card>
          {i.credit_notes.length > 0 && <Card title="Credit notes"><ul className="text-sm">{i.credit_notes.map((c) => <li key={c.number} className="py-1"><div className="flex justify-between"><span>{c.number}</span><span className="tabular">{money(c.amount, i.currency)}</span></div><div className="text-xs text-muted">{c.reason}</div></li>)}</ul></Card>}
        </div>
      </div>
      <ConfirmDialog open={dlg === "issue"} onClose={() => setDlg(null)} title="Issue invoice?" confirmLabel="Issue" message="Issuing assigns a permanent invoice number, locks the lines and notifies the customer. Corrections afterwards require a credit note." onConfirm={() => act("issue", { due_date: v.due_date || null }, "Invoice issued")}>
        <div className="mt-3"><Field label="Due date" hint="Blank = customer's credit terms or the default payment terms"><Input type="date" value={v.due_date} onChange={(e) => setV({ ...v, due_date: e.target.value })} /></Field></div>
      </ConfirmDialog>
      <ConfirmDialog open={dlg === "void"} onClose={() => setDlg(null)} danger title="Void invoice?" confirmLabel="Void" message="A voided invoice keeps its number for audit but no longer counts as revenue. Invoices with payments cannot be voided." onConfirm={() => act("void", { reason: v.reason }, "Invoice voided")}>
        <div className="mt-3"><Field label="Reason" required><Input value={v.reason} onChange={(e) => setV({ ...v, reason: e.target.value })} /></Field></div>
      </ConfirmDialog>
      <Dialog open={dlg === "credit"} onClose={() => setDlg(null)} title="Issue credit note" footer={<><Button variant="secondary" onClick={() => setDlg(null)}>Cancel</Button><Button onClick={() => act("credit-notes", { amount: v.amount, reason: v.reason }, "Credit note issued")}>Issue credit note</Button></>}>
        <div className="grid gap-3"><Field label="Amount" hint={`Up to the balance ${money(i.balance, i.currency)}`}><Input inputMode="decimal" value={v.amount} onChange={(e) => setV({ ...v, amount: e.target.value })} /></Field>
          <Field label="Reason" required><Input value={v.reason} onChange={(e) => setV({ ...v, reason: e.target.value })} /></Field></div>
      </Dialog>
      {dlg === "pay" && <PaymentDialog open onClose={() => setDlg(null)} onSaved={() => { setDlg(null); reload(); }}
        customer={{ id: i.customer_id, code: "", display_name: i.customer_name, email: null, preferred_currency: i.currency }}
        invoice={{ id: i.id, number: i.number!, currency: i.currency, balance: i.balance, due_date: i.due_date }} />}
    </>
  );
}

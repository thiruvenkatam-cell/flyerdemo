"use client";

import { Plus } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { DataTable } from "@/components/data-table";
import { PaymentDialog } from "@/components/payment-dialog";
import { Badge, Button, LinkButton, PageHeader, StatusBadge, Tabs, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { date, humanize, money } from "@/lib/format";

type Inv = { id: string; number: string | null; customer_name: string; invoice_date: string | null; due_date: string | null; currency: string; total: string; balance: string; display_status: string };
type Pay = { id: string; reference: string; customer_name: string; received_on: string; amount: string; currency: string; method: string; unallocated: string; reconciliation_status: string; voided_at: string | null; allocations: { invoice_number: string | null }[] };

function Finance() {
  const { can } = useStaff();
  const toast = useToast();
  const sp = useSearchParams();
  const [tab, setTab] = useState(sp.get("tab") === "payments" ? "payments" : can("invoices.view") ? "invoices" : "payments");
  const [payOpen, setPayOpen] = useState(false);
  const [key, setKey] = useState(0);
  return (
    <>
      <PageHeader title="Invoices & Payments" crumbs={[{ label: "Finance" }, { label: "Invoices & payments" }]}
        subtitle="Creating or issuing an invoice never marks it paid — only recorded payments reduce the balance."
        actions={<>{can("payments.manage") && <Button variant="secondary" onClick={() => setPayOpen(true)}>Record payment</Button>}{can("invoices.manage") && <LinkButton href="/app/invoices/new"><Plus className="h-4 w-4" /> New invoice</LinkButton>}</>} />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "invoices", label: "Invoices", hidden: !can("invoices.view") }, { id: "payments", label: "Payments", hidden: !can("payments.view") }]} />
      {tab === "invoices" ? (
        <DataTable<Inv> endpoint="/invoices" reloadKey={key} rowHref={(r) => `/app/invoices/${r.id}`} searchPlaceholder="Invoice number or customer" extraParams={{ overdue: sp.get("overdue") ? true : undefined }}
          filters={[{ name: "status", label: "Status", options: ["draft", "issued", "partially_paid", "paid", "void"].map((s) => ({ value: s, label: humanize(s) })) }]}
          columns={[
            { key: "no", header: "Invoice", sort: "number", render: (r) => <span className="font-medium">{r.number ?? <Badge>Draft</Badge>}</span> },
            { key: "cust", header: "Customer", render: (r) => r.customer_name },
            { key: "date", header: "Date", sort: "invoice_date", mobileHidden: true, render: (r) => date(r.invoice_date) },
            { key: "due", header: "Due", sort: "due_date", mobileHidden: true, render: (r) => date(r.due_date) },
            { key: "total", header: "Total", sort: "total", className: "text-right", render: (r) => <span className="tabular">{money(r.total, r.currency)}</span> },
            { key: "bal", header: "Balance", className: "text-right", render: (r) => <span className="tabular">{money(r.balance, r.currency)}</span> },
            { key: "st", header: "Status", render: (r) => <StatusBadge status={r.display_status} /> },
          ]} />
      ) : (
        <DataTable<Pay> endpoint="/payments" reloadKey={key} search={false}
          filters={[{ name: "reconciliation_status", label: "Reconciliation", options: [{ value: "unreconciled", label: "Unreconciled" }, { value: "reconciled", label: "Reconciled" }] }]}
          columns={[
            { key: "ref", header: "Payment", render: (r) => <><div className="font-medium">{r.reference}</div><div className="text-xs text-muted">{humanize(r.method)}</div></> },
            { key: "cust", header: "Customer", render: (r) => r.customer_name },
            { key: "date", header: "Received", sort: "received_on", render: (r) => date(r.received_on) },
            { key: "amt", header: "Amount", sort: "amount", className: "text-right", render: (r) => <span className="tabular">{money(r.amount, r.currency)}</span> },
            { key: "alloc", header: "Applied to", mobileHidden: true, render: (r) => r.allocations.map((a) => a.invoice_number).join(", ") || "—" },
            { key: "un", header: "Unallocated", className: "text-right", mobileHidden: true, render: (r) => <span className="tabular">{money(r.unallocated, r.currency)}</span> },
            { key: "rec", header: "Status", render: (r) => r.voided_at ? <StatusBadge status="void" /> : <StatusBadge status={r.reconciliation_status} /> },
            { key: "act", header: "", render: (r) => !r.voided_at && r.reconciliation_status === "unreconciled" && can("payments.reconcile") ? <Button size="sm" variant="ghost" onClick={async () => { await api(`/payments/${r.id}/reconcile`, { method: "POST" }); toast("success", "Reconciled"); setKey((k) => k + 1); }}>Reconcile</Button> : null },
          ]} />
      )}
      <PaymentDialog open={payOpen} onClose={() => setPayOpen(false)} onSaved={() => { setPayOpen(false); setKey((k) => k + 1); }} />
    </>
  );
}

export default function Page() { return <Suspense><Finance /></Suspense>; }

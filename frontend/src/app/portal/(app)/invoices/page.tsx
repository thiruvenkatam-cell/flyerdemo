"use client";

import { Download } from "lucide-react";
import { Card, EmptyState, ErrorBox, PageHeader, Spinner, StatusBadge } from "@/components/ui";
import { downloadUrl } from "@/lib/api";
import { date, money } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type I = { id: string; number: string; invoice_date: string; due_date: string; currency: string; total: string; balance: string; status: string };

export default function Invoices() {
  const { data, error, loading } = useApi<I[]>("/portal/invoices");
  return (
    <>
      <PageHeader title="Invoices" subtitle="Balances reflect payments we have recorded. If you have just paid, it may take a little time to appear." />
      {error ? <ErrorBox error={error} /> : loading || !data ? <Spinner /> : data.length === 0 ? <Card><EmptyState title="No invoices" /></Card> : (
        <Card bodyClassName="p-0"><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="bg-surface-2 text-left text-xs text-muted"><th className="px-3 py-2">Invoice</th><th className="px-3 py-2">Date</th><th className="px-3 py-2">Due</th><th className="px-3 py-2 text-right">Total</th><th className="px-3 py-2 text-right">Balance</th><th className="px-3 py-2">Status</th><th /></tr></thead>
          <tbody>{data.map((i) => <tr key={i.id} className="border-t border-border"><td className="px-3 py-2 font-medium">{i.number}</td><td className="px-3 py-2">{date(i.invoice_date)}</td><td className="px-3 py-2">{date(i.due_date)}</td>
            <td className="tabular px-3 py-2 text-right">{money(i.total, i.currency)}</td><td className="tabular px-3 py-2 text-right">{money(i.balance, i.currency)}</td><td className="px-3 py-2"><StatusBadge status={i.status} /></td>
            <td className="px-3 py-2"><a aria-label={`Download ${i.number}`} href={downloadUrl(`/portal/invoices/${i.id}/pdf`)} className="rounded p-1.5 hover:bg-surface-2"><Download className="h-4 w-4" /></a></td></tr>)}</tbody></table></div></Card>
      )}
    </>
  );
}

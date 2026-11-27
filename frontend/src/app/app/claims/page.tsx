"use client";

import { Plus } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { DataTable } from "@/components/data-table";
import { apiErrors } from "@/components/form-helpers";
import { CurrencySelect } from "@/components/pickers";
import { Alert, Button, Dialog, Field, Input, PageHeader, Select, StatusBadge, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { CLAIM_STATUSES } from "@/lib/constants";
import { date, humanize, money } from "@/lib/format";

type Row = { id: string; reference: string; customer_name: string; category: string; status: string; claimed_amount: string; approved_amount: string | null; currency: string; liability_cap: string | null; filed_within_deadline: boolean | null; created_at: string };

function Claims() {
  const { can } = useStaff();
  const router = useRouter();
  const sp = useSearchParams();
  const [open, setOpen] = useState(false);
  const [v, setV] = useState({ shipment: "", category: "damage", description: "", claimed_amount: "", currency: "INR", requested_remedy: "compensation" });
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { const s = sp.get("new"); if (s) { setV((x) => ({ ...x, shipment: s })); setOpen(true); } }, [sp]);
  const create = async () => {
    setErr(null);
    try {
      let sid = v.shipment.trim();
      if (!/^[0-9a-f-]{36}$/.test(sid)) {
        const hits = await api<{ type: string; id: string }[]>(`/search?q=${encodeURIComponent(sid)}`);
        sid = hits.find((h) => h.type === "shipment")?.id ?? "";
        if (!sid) throw new Error("Shipment not found");
      }
      const c = await api<{ id: string }>("/claims", { body: { shipment_id: sid, category: v.category, description: v.description, claimed_amount: v.claimed_amount, currency: v.currency, requested_remedy: v.requested_remedy } });
      router.push(`/app/claims/${c.id}`);
    } catch (e) { setErr(apiErrors(e).general); }
  };
  return (
    <>
      <PageHeader title="Claims" crumbs={[{ label: "Support" }, { label: "Claims" }]} subtitle="Compensation is never approved automatically. Liability caps come from the configured claim policy."
        actions={can("claims.manage") && <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" /> New claim</Button>} />
      <DataTable<Row> endpoint="/claims" rowHref={(r) => `/app/claims/${r.id}`}
        filters={[{ name: "status", label: "Status", options: CLAIM_STATUSES.map((s) => ({ value: s, label: humanize(s) })) }]}
        columns={[
          { key: "ref", header: "Claim", render: (r) => <span className="font-medium">{r.reference}</span> },
          { key: "cust", header: "Customer", render: (r) => r.customer_name },
          { key: "cat", header: "Category", render: (r) => humanize(r.category) },
          { key: "amt", header: "Claimed", sort: "claimed_amount", className: "text-right", render: (r) => <span className="tabular">{money(r.claimed_amount, r.currency)}</span> },
          { key: "cap", header: "Policy cap", className: "text-right", mobileHidden: true, render: (r) => <span className="tabular">{r.liability_cap ? money(r.liability_cap, r.currency) : "—"}</span> },
          { key: "st", header: "Status", sort: "status", render: (r) => <StatusBadge status={r.status} /> },
          { key: "dl", header: "In deadline", mobileHidden: true, render: (r) => r.filed_within_deadline === null ? "—" : r.filed_within_deadline ? "Yes" : <span className="text-danger">No</span> },
          { key: "at", header: "Filed", sort: "created_at", mobileHidden: true, render: (r) => date(r.created_at) },
        ]} />
      <Dialog open={open} onClose={() => setOpen(false)} title="New claim" footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button onClick={create} disabled={!v.shipment || !v.claimed_amount || v.description.length < 3}>Create claim</Button></>}>
        <div className="grid gap-3 sm:grid-cols-2">
          {err && <div className="sm:col-span-2"><Alert tone="danger">{err}</Alert></div>}
          <Field label="Shipment (reference or tracking no.)" required className="sm:col-span-2"><Input value={v.shipment} onChange={(e) => setV({ ...v, shipment: e.target.value })} /></Field>
          <Field label="Category"><Select value={v.category} onChange={(e) => setV({ ...v, category: e.target.value })}>{["loss", "damage", "shortage", "delay", "other"].map((c) => <option key={c} value={c}>{c}</option>)}</Select></Field>
          <Field label="Requested remedy"><Select value={v.requested_remedy} onChange={(e) => setV({ ...v, requested_remedy: e.target.value })}>{["refund", "compensation", "replacement", "other"].map((c) => <option key={c} value={c}>{c}</option>)}</Select></Field>
          <Field label="Claimed amount" required><Input inputMode="decimal" value={v.claimed_amount} onChange={(e) => setV({ ...v, claimed_amount: e.target.value })} /></Field>
          <Field label="Currency"><CurrencySelect value={v.currency} onChange={(x) => setV({ ...v, currency: x })} /></Field>
          <Field label="Description" required className="sm:col-span-2"><Textarea value={v.description} onChange={(e) => setV({ ...v, description: e.target.value })} /></Field>
        </div>
      </Dialog>
    </>
  );
}

export default function Page() { return <Suspense><Claims /></Suspense>; }

"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { Alert, Button, Card, Dialog, EmptyState, ErrorBox, Field, Input, PageHeader, Select, Spinner, StatusBadge, Textarea, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { usePortal } from "@/lib/auth";
import { TICKET_CATEGORIES } from "@/lib/constants";
import { dateTime, humanize } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type T = { id: string; reference: string; subject: string; category: string; status: string; created_at: string; updated_at: string };

function Support() {
  const { user } = usePortal();
  const toast = useToast();
  const sp = useSearchParams();
  const { data, error, loading, reload } = useApi<T[]>("/portal/tickets");
  const [open, setOpen] = useState(false);
  const [v, setV] = useState({ category: "tracking_enquiry", subject: "", description: "" });
  const [err, setErr] = useState<string | null>(null);
  const shipment = sp.get("shipment");
  useEffect(() => { if (shipment) setOpen(true); }, [shipment]);
  return (
    <>
      <PageHeader title="Support" actions={<Button onClick={() => setOpen(true)}>New request</Button>} />
      {error ? <ErrorBox error={error} /> : loading || !data ? <Spinner /> : data.length === 0 ? <Card><EmptyState title="No support requests" /></Card> : (
        <Card bodyClassName="p-0"><ul className="divide-y divide-border">{data.map((t) => (
          <li key={t.id}><Link href={`/portal/support/${t.id}`} className="flex items-center justify-between gap-2 px-3 py-2 text-sm hover:bg-surface-2">
            <div><b>{t.reference}</b> {t.subject}<div className="text-xs text-muted">{humanize(t.category)} · updated {dateTime(t.updated_at)}</div></div><StatusBadge status={t.status} /></Link></li>
        ))}</ul></Card>
      )}
      <Dialog open={open} onClose={() => setOpen(false)} title="New support request" footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={v.subject.length < 3 || v.description.length < 3} onClick={async () => {
        setErr(null);
        try { await api("/portal/tickets", { body: { customer_id: user!.accounts[0].customer_id, shipment_id: shipment, ...v } }); toast("success", "Request sent — we will reply here and by email"); setOpen(false); reload(); }
        catch (e) { setErr(apiErrors(e).general); }
      }}>Send</Button></>}>
        <div className="grid gap-3">
          {err && <Alert tone="danger">{err}</Alert>}
          {shipment && <p className="text-xs text-muted">Linked to the shipment you were viewing.</p>}
          <Field label="Topic"><Select value={v.category} onChange={(e) => setV({ ...v, category: e.target.value })}>{TICKET_CATEGORIES.map((c) => <option key={c} value={c}>{humanize(c)}</option>)}</Select></Field>
          <Field label="Subject" required><Input value={v.subject} onChange={(e) => setV({ ...v, subject: e.target.value })} /></Field>
          <Field label="How can we help?" required><Textarea value={v.description} onChange={(e) => setV({ ...v, description: e.target.value })} /></Field>
        </div>
      </Dialog>
    </>
  );
}

export default function Page() { return <Suspense><Support /></Suspense>; }

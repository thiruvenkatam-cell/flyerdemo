"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { Alert, Badge, Button, Card, Dialog, EmptyState, ErrorBox, Field, Input, PageHeader, Select, Spinner, Textarea, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type C = { id: string; code: string; name: string; kind: string; adapter: string; is_active: boolean; sync_enabled: boolean; last_sync_success_at: string | null; last_sync_error: string | null;
  consecutive_failures: number; contact_email: string | null; contact_phone: string | null; integration: { label: string; configured: boolean; status: string } };

export default function Carriers() {
  const { can } = useStaff();
  const toast = useToast();
  const { data, error, loading, reload } = useApi<C[]>("/carriers");
  const [open, setOpen] = useState(false);
  const [v, setV] = useState({ code: "", name: "", kind: "carrier", adapter: "manual", contact_email: "", contact_phone: "", notes: "" });
  const [err, setErr] = useState<string | null>(null);
  if (error) return <ErrorBox error={error} />;
  return (
    <>
      <PageHeader title="Carriers & Partners" crumbs={[{ label: "Operations" }, { label: "Carriers" }]}
        subtitle="Live API tracking is only used where an official integration is configured with valid credentials. Otherwise tracking is updated manually."
        actions={can("carriers.manage") && <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" /> Add carrier / partner</Button>} />
      {loading || !data ? <Spinner /> : data.length === 0 ? <Card><EmptyState title="No carriers configured" /></Card> : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{data.map((c) => (
          <Link key={c.id} href={`/app/carriers/${c.id}`}><Card title={<span>{c.name} <span className="font-normal text-muted">{c.code}</span></span>} actions={!c.is_active && <Badge tone="danger">Inactive</Badge>} className="h-full transition-colors hover:border-ring">
            <p className="text-sm capitalize">{c.kind}</p>
            <p className="mt-1 text-sm"><Badge tone={c.integration.status === "configured" ? "success" : c.integration.status === "manual" ? "neutral" : "warning"}>{c.integration.status}</Badge> <span className="text-xs text-muted">{c.integration.label}</span></p>
            {c.sync_enabled && <p className="mt-1 text-xs text-muted">Last successful sync: {dateTime(c.last_sync_success_at)}</p>}
            {c.last_sync_error && <p className="mt-1 text-xs text-danger">Last error: {c.last_sync_error}</p>}
          </Card></Link>
        ))}</div>
      )}
      <Dialog open={open} onClose={() => setOpen(false)} title="Add carrier / partner" footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
        <Button onClick={async () => { setErr(null); try { await api("/carriers", { body: { ...v, contact_email: v.contact_email || null, contact_phone: v.contact_phone || null, notes: v.notes || null } }); toast("success", "Carrier added"); setOpen(false); reload(); } catch (e) { setErr(apiErrors(e).general); } }}>Save</Button></>}>
        <div className="grid gap-3 sm:grid-cols-2">
          {err && <div className="sm:col-span-2"><Alert tone="danger">{err}</Alert></div>}
          <Field label="Code" hint="Uppercase, e.g. DHL_EXPRESS"><Input value={v.code} onChange={(e) => setV({ ...v, code: e.target.value.toUpperCase() })} /></Field>
          <Field label="Name"><Input value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} /></Field>
          <Field label="Type"><Select value={v.kind} onChange={(e) => setV({ ...v, kind: e.target.value })}><option value="carrier">Carrier</option><option value="partner">Partner</option><option value="agent">Agent</option></Select></Field>
          <Field label="Tracking integration"><Select value={v.adapter} onChange={(e) => setV({ ...v, adapter: e.target.value })}><option value="manual">Manual updates</option><option value="fixture">Test fixtures (development only)</option></Select></Field>
          <Field label="Contact email"><Input value={v.contact_email} onChange={(e) => setV({ ...v, contact_email: e.target.value })} /></Field>
          <Field label="Contact phone"><Input value={v.contact_phone} onChange={(e) => setV({ ...v, contact_phone: e.target.value })} /></Field>
          <Field label="Notes" className="sm:col-span-2"><Textarea value={v.notes} onChange={(e) => setV({ ...v, notes: e.target.value })} /></Field>
        </div>
      </Dialog>
    </>
  );
}

"use client";

import { Phone } from "lucide-react";
import { useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { Alert, Button, Card, Dialog, EmptyState, ErrorBox, Field, Input, PageHeader, Select, Spinner, StatusBadge, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { DELIVERY_RESULTS } from "@/lib/constants";
import { date, humanize } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type Addr = { line1: string; city: string; postal_code?: string | null; country_code: string };
type Tasks = { pickups: { id: string; reference: string; scheduled_date: string; window_start: string | null; window_end: string | null; address: Addr; contact_name: string | null; contact_phone: string | null; package_count: number; instructions: string | null; status: string; version: number }[];
  deliveries: { id: string; reference: string; consignee: { name: string; phone: string | null; address: Addr }; package_count: number; status: string }[] };

/** Mobile-first view for pickup/delivery agents: only their own assignments. No GPS tracking is collected. */
export default function MyTasks() {
  const toast = useToast();
  const { data, error, loading, reload } = useApi<Tasks>("/tasks/my");
  const [pod, setPod] = useState<Tasks["deliveries"][number] | null>(null);
  const [f, setF] = useState({ result: "delivered", recipient_name: "", failure_reason: "" });
  const [file, setFile] = useState<File | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const pickup = async (id: string, version: number, status: string, extra: object = {}) => {
    try { await api(`/pickups/${id}`, { method: "PATCH", body: { version, status, ...extra } }); toast("success", `Pickup ${humanize(status)}`); reload(); }
    catch (e) { toast("danger", apiErrors(e).general); }
  };
  const submitPod = async () => {
    if (!pod) return;
    setBusy(true); setErr(null);
    try {
      let photo: string | null = null;
      if (file) {
        const form = new FormData(); form.append("file", file); form.append("document_type_code", "proof_of_delivery"); form.append("shipment_id", pod.id); form.append("customer_visible", "true");
        photo = (await api<{ id: string }>("/documents", { form })).id;
      }
      await api(`/shipments/${pod.id}/delivery-attempts`, { body: { result: f.result, recipient_name: f.recipient_name || null, failure_reason: f.failure_reason || null, photo_document_id: photo } });
      toast("success", "Delivery recorded"); setPod(null); setFile(null); reload();
    } catch (e) { setErr(apiErrors(e).general); } finally { setBusy(false); }
  };

  if (error) return <ErrorBox error={error} />;
  if (loading || !data) return <Spinner />;
  return (
    <>
      <PageHeader title="My tasks" subtitle="Only pickups and deliveries assigned to you are shown." />
      <h2 className="mb-2 text-sm font-semibold">Pickups ({data.pickups.length})</h2>
      {data.pickups.length === 0 ? <Card><EmptyState title="No pickups assigned" /></Card> : (
        <div className="grid gap-3 md:grid-cols-2">{data.pickups.map((p) => (
          <Card key={p.id} title={`${p.reference} · ${date(p.scheduled_date)}`} actions={<StatusBadge status={p.status} />}>
            <p className="text-sm">{p.address.line1}, {p.address.city} {p.address.postal_code ?? ""}</p>
            <p className="text-sm">{p.contact_name} {p.contact_phone && <a className="ml-1 inline-flex items-center gap-1 text-brand" href={`tel:${p.contact_phone}`}><Phone className="h-3 w-3" />{p.contact_phone}</a>}</p>
            <p className="tabular text-sm text-muted">{p.window_start ? `${p.window_start.slice(0, 5)}–${p.window_end?.slice(0, 5) ?? ""}` : "Any time"} · {p.package_count} pcs</p>
            {p.instructions && <p className="mt-1 text-xs">{p.instructions}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              {p.status !== "en_route" && <Button size="sm" variant="secondary" onClick={() => pickup(p.id, p.version, "en_route")}>On my way</Button>}
              <Button size="sm" onClick={() => pickup(p.id, p.version, "collected", { collected_package_count: p.package_count })}>Collected all</Button>
              <Button size="sm" variant="ghost" onClick={() => { const r = prompt("Why did the pickup fail?"); if (r) pickup(p.id, p.version, "failed", { failure_reason: r }); }}>Failed</Button>
            </div>
          </Card>
        ))}</div>
      )}
      <h2 className="mb-2 mt-6 text-sm font-semibold">Deliveries ({data.deliveries.length})</h2>
      {data.deliveries.length === 0 ? <Card><EmptyState title="No deliveries assigned" /></Card> : (
        <div className="grid gap-3 md:grid-cols-2">{data.deliveries.map((d) => (
          <Card key={d.id} title={d.reference} actions={<StatusBadge status={d.status} />}>
            <p className="text-sm font-medium">{d.consignee.name}</p>
            <p className="text-sm">{d.consignee.address.line1}, {d.consignee.address.city}</p>
            {d.consignee.phone && <a className="text-sm text-brand" href={`tel:${d.consignee.phone}`}>{d.consignee.phone}</a>}
            <div className="mt-3"><Button size="sm" onClick={() => { setPod(d); setErr(null); setF({ result: "delivered", recipient_name: "", failure_reason: "" }); }}>Record delivery</Button></div>
          </Card>
        ))}</div>
      )}
      <Dialog open={!!pod} onClose={() => setPod(null)} title={`Delivery — ${pod?.reference ?? ""}`} footer={<><Button variant="secondary" onClick={() => setPod(null)}>Cancel</Button><Button loading={busy} onClick={submitPod}>Save</Button></>}>
        <div className="grid gap-3">
          {err && <Alert tone="danger">{err}</Alert>}
          <Field label="Result"><Select value={f.result} onChange={(e) => setF({ ...f, result: e.target.value })}>{DELIVERY_RESULTS.map((r) => <option key={r} value={r}>{humanize(r)}</option>)}</Select></Field>
          {f.result === "delivered" ? <Field label="Received by" required><Input value={f.recipient_name} onChange={(e) => setF({ ...f, recipient_name: e.target.value })} /></Field>
            : <Field label="Reason" required><Input value={f.failure_reason} onChange={(e) => setF({ ...f, failure_reason: e.target.value })} /></Field>}
          <Field label="Photo evidence (optional)" hint="Only take photos where permitted. Stored privately."><input type="file" accept="image/*" capture="environment" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
        </div>
      </Dialog>
    </>
  );
}

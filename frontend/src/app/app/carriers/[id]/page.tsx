"use client";

import { Plus, Trash2 } from "lucide-react";
import { use, useEffect, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { Alert, Badge, Button, Card, Checkbox, ErrorBox, Field, Input, KV, PageHeader, Select, Spinner, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useReference } from "@/lib/reference";

type C = { id: string; code: string; name: string; kind: string; adapter: string; tracking_url_template: string | null; contact_email: string | null; contact_phone: string | null; is_active: boolean;
  sync_enabled: boolean; last_sync_at: string | null; last_sync_success_at: string | null; last_sync_error: string | null; consecutive_failures: number; notes: string | null;
  integration: { label: string; configured: boolean; status: string; polling: boolean }; mappings: { id: string; external_code: string; status_code: string; description: string | null }[] };

export default function CarrierDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useStaff();
  const { ref } = useReference();
  const toast = useToast();
  const { data: c, error, loading, reload } = useApi<C>(`/carriers/${id}`);
  const [maps, setMaps] = useState<{ external_code: string; status_code: string; description: string }[]>([]);
  const [active, setActive] = useState(true);
  const [sync, setSync] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { if (c) { setMaps(c.mappings.map((m) => ({ external_code: m.external_code, status_code: m.status_code, description: m.description ?? "" }))); setActive(c.is_active); setSync(c.sync_enabled); } }, [c]);
  if (error) return <ErrorBox error={error} />;
  if (loading || !c) return <Spinner />;
  const manage = can("carriers.manage");
  return (
    <>
      <PageHeader title={c.name} subtitle={c.code} crumbs={[{ label: "Carriers", href: "/app/carriers" }, { label: c.code }]} />
      {err && <div className="mb-4"><Alert tone="danger">{err}</Alert></div>}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Integration">
          <KV items={[["Adapter", c.integration.label], ["Status", <Badge key="s" tone={c.integration.status === "configured" ? "success" : c.integration.status === "manual" ? "neutral" : "warning"}>{c.integration.status}</Badge>],
            ["Last sync", dateTime(c.last_sync_at)], ["Last success", dateTime(c.last_sync_success_at)], ["Consecutive failures", c.consecutive_failures], ["Last error", c.last_sync_error],
            ["Contact", [c.contact_email, c.contact_phone].filter(Boolean).join(" · ") || "—"], ["Notes", c.notes]]} />
          {c.integration.status === "unconfigured" && <div className="mt-3"><Alert tone="warning">This integration is not configured. No live tracking data will be fetched; update shipments manually.</Alert></div>}
          {manage && <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-border pt-3">
            <Checkbox label="Active" checked={active} onChange={(e) => setActive(e.target.checked)} />
            <Checkbox label="Automatic tracking sync" checked={sync} disabled={!c.integration.polling} onChange={(e) => setSync(e.target.checked)} />
            <Button size="sm" onClick={async () => { setErr(null); try { await api(`/carriers/${id}`, { method: "PUT", body: { code: c.code, name: c.name, kind: c.kind, adapter: c.adapter, tracking_url_template: c.tracking_url_template, contact_email: c.contact_email, contact_phone: c.contact_phone, is_active: active, sync_enabled: sync, notes: c.notes } }); toast("success", "Saved"); reload(); } catch (e) { setErr(apiErrors(e).general); } }}>Save</Button>
          </div>}
        </Card>
        <Card title="Status code mappings" actions={manage && <Button size="sm" variant="secondary" onClick={() => setMaps([...maps, { external_code: "", status_code: "in_transit", description: "" }])}><Plus className="h-4 w-4" /> Add</Button>}>
          <p className="mb-3 text-xs text-muted">Maps the carrier's own status codes to Flyer statuses. Unmapped codes are stored as internal notes and do not change the shipment status.</p>
          <div className="grid gap-2">{maps.map((m, i) => (
            <div key={i} className="grid grid-cols-[1fr_1.4fr_36px] gap-2">
              <Input aria-label="Carrier code" disabled={!manage} placeholder="Carrier code" value={m.external_code} onChange={(e) => setMaps(maps.map((x, j) => (j === i ? { ...x, external_code: e.target.value } : x)))} />
              <Select aria-label="Flyer status" disabled={!manage} value={m.status_code} onChange={(e) => setMaps(maps.map((x, j) => (j === i ? { ...x, status_code: e.target.value } : x)))}>{ref?.statuses.map((s) => <option key={s.code} value={s.code}>{s.label}</option>)}</Select>
              {manage && <Button size="sm" variant="ghost" aria-label="Remove mapping" onClick={() => setMaps(maps.filter((_, j) => j !== i))}><Trash2 className="h-4 w-4" /></Button>}
            </div>
          ))}</div>
          {manage && <Button className="mt-3" size="sm" onClick={async () => { setErr(null); try { await api(`/carriers/${id}/mappings`, { method: "PUT", body: maps.filter((m) => m.external_code.trim()).map((m) => ({ ...m, description: m.description || null })) }); toast("success", "Mappings saved"); reload(); } catch (e) { setErr(apiErrors(e).general); } }}>Save mappings</Button>}
        </Card>
      </div>
      {manage && <div className="mt-4 max-w-md"><Field label="Tracking URL template" hint="https://… with {tracking} placeholder (optional)"><Input disabled value={c.tracking_url_template ?? ""} /></Field></div>}
    </>
  );
}

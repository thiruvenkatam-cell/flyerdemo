"use client";

import { Download, Upload } from "lucide-react";
import Link from "next/link";
import { use, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { ShipmentProgress } from "@/components/shipment-progress";
import { Alert, Card, EmptyState, ErrorBox, KV, PageHeader, Spinner, StatusBadge, useToast } from "@/components/ui";
import { api, downloadUrl } from "@/lib/api";
import { date, dateTime, humanize, money } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type Party = { name: string; company?: string | null; phone?: string | null; address: { line1: string; city: string; postal_code?: string | null; country_code: string } };
type S = { id: string; reference: string; tracking_number: string; status: string; status_category: string; status_code: string; origin: string; destination: string; package_count: number; estimated_delivery_from: string | null;
  estimated_delivery_to: string | null; delivered_at: string | null; sender: Party; consignee: Party; contents_description: string; declared_value: string; declared_currency: string; actual_weight_kg: string; service: string;
  shipping_term: { code: string; name: string; wording: string } | null; events: { time: string; status: string | null; message: string | null; location: string | null }[];
  customs: { status: string; estimated_duties: string | null; estimated_taxes: string | null; estimate_currency: string | null; estimate_note: string | null; assessed_duties: string | null; assessed_taxes: string | null; assessed_currency: string | null } | null;
  document_requests: { id: string; document_type_code: string; document_type: string; message: string | null; due_date: string | null }[];
  documents: { id: string; document_type_code: string; original_filename: string; uploaded_at: string; review_status: string; size_bytes: number }[];
  proof_of_delivery: { delivered_at: string; recipient_name: string | null } | null };

export default function PortalShipment({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const toast = useToast();
  const { data: s, error, loading, reload } = useApi<S>(`/portal/shipments/${id}`);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  if (error) return <ErrorBox error={error} />;
  if (loading || !s) return <Spinner />;
  const upload = async (code: string, file: File | undefined) => {
    if (!file) return;
    setBusy(code); setErr(null);
    const form = new FormData(); form.append("file", file); form.append("document_type_code", code);
    try { await api(`/portal/shipments/${id}/documents`, { form }); toast("success", "Document uploaded — our team will review it"); reload(); } catch (e) { setErr(apiErrors(e).general); } finally { setBusy(null); }
  };
  const c = s.customs;
  const customsItems: [string, string][] = c ? [["Status", humanize(c.status)]] : [];
  if (c && (c.estimated_duties || c.estimated_taxes)) customsItems.push(["Estimated duties / taxes", `${money(c.estimated_duties, c.estimate_currency)} / ${money(c.estimated_taxes, c.estimate_currency)}`]);
  if (c && (c.assessed_duties || c.assessed_taxes)) customsItems.push(["Assessed duties / taxes", `${money(c.assessed_duties, c.assessed_currency)} / ${money(c.assessed_taxes, c.assessed_currency)}`]);
  return (
    <>
      <PageHeader title={s.reference} subtitle={<>Tracking <b className="tabular">{s.tracking_number}</b> · {s.origin} → {s.destination}</>} crumbs={[{ label: "Shipments", href: "/portal" }, { label: s.reference }]}
        actions={<><StatusBadge status={s.delivered_at ? "delivered" : s.status_category} label={s.status} /><Link className="text-sm text-brand hover:underline" href={`/portal/support?shipment=${s.id}`}>Get help</Link></>} />
      <div className="animate-in mb-5 rounded-2xl border border-border bg-surface px-4 py-5 shadow-card sm:px-8"><ShipmentProgress code={s.status_code} category={s.status_category} /></div>
      {err && <div className="mb-4"><Alert tone="danger">{err}</Alert></div>}
      {s.document_requests.length > 0 && (
        <div className="mb-4"><Card title="Documents we need from you" className="border-warning">
          <ul className="grid gap-3">{s.document_requests.map((r) => (
            <li key={r.id} className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div><p className="font-medium">{r.document_type}</p>{r.message && <p className="text-sm text-muted">{r.message}</p>}{r.due_date && <p className="text-xs text-warning">Needed by {date(r.due_date)}</p>}</div>
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md bg-brand px-3 py-2 text-sm font-medium text-white dark:text-[#0f1220]">
                <Upload className="h-4 w-4" aria-hidden />{busy === r.document_type_code ? "Uploading…" : "Upload"}
                <input type="file" className="sr-only" accept=".pdf,.jpg,.jpeg,.png,.webp" disabled={!!busy} onChange={(e) => upload(r.document_type_code, e.target.files?.[0])} />
              </label>
            </li>
          ))}</ul>
          <p className="mt-2 text-xs text-muted">PDF, JPEG, PNG or WEBP up to 15 MB. Files are stored privately and only shared with staff handling your shipment.</p>
        </Card></div>
      )}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="grid content-start gap-4 lg:col-span-2">
          <Card title="Tracking history">
            {s.events.length === 0 ? <EmptyState title="No updates yet" /> : (
              <ol className="relative ml-2 border-l border-border">{s.events.map((e, i) => (
                <li key={i} className="mb-4 ml-4"><span className="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full border-2 border-surface bg-brand" aria-hidden />
                  <p className="text-sm font-medium">{e.status ?? "Update"}</p><p className="text-xs text-muted">{dateTime(e.time)}{e.location ? ` · ${e.location}` : ""}</p>{e.message && e.message !== e.status && <p className="text-sm">{e.message}</p>}</li>
              ))}</ol>
            )}
          </Card>
          <Card title="Documents" bodyClassName="p-0">
            {s.documents.length === 0 ? <EmptyState title="No documents shared yet" /> : <ul className="divide-y divide-border">{s.documents.map((d) => (
              <li key={d.id} className="flex items-center justify-between gap-2 px-3 py-2 text-sm"><div className="min-w-0"><p className="truncate">{humanize(d.document_type_code)}</p><p className="truncate text-xs text-muted">{d.original_filename} · {dateTime(d.uploaded_at)}</p></div>
                <div className="flex items-center gap-2"><StatusBadge status={d.review_status} /><a aria-label={`Download ${d.original_filename}`} className="rounded p-1.5 hover:bg-surface-2" href={downloadUrl(`/portal/documents/${d.id}/download`)}><Download className="h-4 w-4" /></a></div></li>
            ))}</ul>}
          </Card>
        </div>
        <div className="grid content-start gap-4">
          <Card title="Delivery">
            {s.proof_of_delivery ? <KV cols={1} items={[["Delivered", dateTime(s.proof_of_delivery.delivered_at)], ["Received by", s.proof_of_delivery.recipient_name]]} />
              : <KV cols={1} items={[["Estimated delivery", s.estimated_delivery_to ? `${date(s.estimated_delivery_from)} – ${date(s.estimated_delivery_to)}` : "To be confirmed"]]} />}
            {!s.delivered_at && <p className="mt-2 text-xs text-muted">Delivery dates are estimates and may change, for example during customs clearance.</p>}
          </Card>
          {c && <Card title="Customs">
            <KV cols={1} items={customsItems} />
            {c.estimate_note && <p className="mt-2 text-xs text-warning">{c.estimate_note}</p>}
            {s.shipping_term && <p className="mt-2 text-xs text-muted"><b>{s.shipping_term.code}</b>: {s.shipping_term.wording}</p>}
          </Card>}
          <Card title="Shipment"><KV cols={1} items={[["Service", s.service], ["Contents", s.contents_description], ["Declared value", money(s.declared_value, s.declared_currency)], ["Pieces / weight", `${s.package_count} / ${s.actual_weight_kg} kg`],
            ["From", `${s.sender.name}, ${s.sender.address.city}`], ["To", `${s.consignee.name}, ${s.consignee.address.city}`]]} /></Card>
          <Link href={`/portal/claims?shipment=${s.id}`} className="text-center text-sm text-brand hover:underline">Report loss or damage</Link>
        </div>
      </div>
    </>
  );
}

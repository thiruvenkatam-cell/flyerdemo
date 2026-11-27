"use client";

import { Download, Upload } from "lucide-react";
import { useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { Alert, Badge, Button, Card, Checkbox, EmptyState, Select, Spinner, StatusBadge, useToast } from "@/components/ui";
import { api, downloadUrl } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useReference } from "@/lib/reference";

export type Doc = { id: string; document_type_code: string; original_filename: string; content_type: string; size_bytes: number; version_no: number; is_sensitive: boolean; customer_visible: boolean;
  review_status: string; review_note: string | null; uploaded_at: string; uploaded_by_name: string | null; supersedes_id: string | null };

/** Upload + list + review documents attached to a shipment, claim or ticket. */
export function DocumentsPanel({ scope, title = "Documents", onUploaded }: { scope: { shipment_id?: string; claim_id?: string; ticket_id?: string }; title?: string; onUploaded?: (d: Doc) => void }) {
  const { can } = useStaff();
  const { ref } = useReference();
  const toast = useToast();
  const query = new URLSearchParams(Object.entries(scope).filter(([, v]) => v) as [string, string][]).toString();
  const { data, reload, error } = useApi<Doc[]>(can("documents.view") ? `/documents?${query}` : null);
  const [type, setType] = useState("commercial_invoice");
  const [file, setFile] = useState<File | null>(null);
  const [visible, setVisible] = useState(true);
  const [replace, setReplace] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const typeName = (c: string) => ref?.document_types.find((t) => t.code === c)?.name ?? c;

  const upload = async () => {
    if (!file) return;
    setBusy(true); setErr(null);
    const form = new FormData();
    form.append("file", file); form.append("document_type_code", type); form.append("customer_visible", String(visible));
    Object.entries(scope).forEach(([k, v]) => v && form.append(k, v));
    if (replace) form.append("supersedes_id", replace);
    try { const d = await api<Doc>("/documents", { form }); toast("success", "Document uploaded"); setFile(null); setReplace(""); onUploaded?.(d); reload(); }
    catch (e) { setErr(apiErrors(e).general); } finally { setBusy(false); }
  };
  const review = async (id: string, status: "approved" | "rejected") => { await api(`/documents/${id}/review`, { body: { status } }); reload(); };

  return (
    <Card title={title} bodyClassName="p-0">
      {can("documents.upload") || can("tasks.field") ? (
        <div className="grid gap-2 border-b border-border p-3 sm:grid-cols-[1fr_1fr_auto]">
          <Select aria-label="Document type" value={type} onChange={(e) => setType(e.target.value)}>
            {(ref?.document_types || []).filter((t) => t.is_active).map((t) => <option key={t.code} value={t.code}>{t.name}{t.is_sensitive ? " (restricted)" : ""}</option>)}
          </Select>
          <input aria-label="File" type="file" accept=".pdf,.jpg,.jpeg,.png,.webp,application/pdf,image/*" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-sm" />
          <Button size="sm" onClick={upload} loading={busy} disabled={!file}><Upload className="h-4 w-4" /> Upload</Button>
          <div className="flex flex-wrap items-center gap-4 sm:col-span-3">
            <Checkbox label="Visible to customer" checked={visible} onChange={(e) => setVisible(e.target.checked)} />
            {data && data.some((d) => d.document_type_code === type) && (
              <Select aria-label="Replace existing" value={replace} onChange={(e) => setReplace(e.target.value)} className="w-auto">
                <option value="">Add as new document</option>
                {data.filter((d) => d.document_type_code === type).map((d) => <option key={d.id} value={d.id}>Replace {d.original_filename} (v{d.version_no})</option>)}
              </Select>
            )}
            <span className="text-xs text-muted">PDF, JPEG, PNG or WEBP · checked for type and size · stored privately</span>
          </div>
          {err && <div className="sm:col-span-3"><Alert tone="danger">{err}</Alert></div>}
        </div>
      ) : null}
      {error ? <div className="p-3"><Alert tone="danger">{error.message}</Alert></div> : !data ? (can("documents.view") ? <Spinner /> : <p className="p-3 text-sm text-muted">No document access.</p>) : data.length === 0 ? <EmptyState title="No documents" /> : (
        <ul className="divide-y divide-border">{data.map((d) => (
          <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
            <div className="min-w-0">
              <div className="font-medium">{typeName(d.document_type_code)} {d.version_no > 1 && <Badge>v{d.version_no}</Badge>} {d.is_sensitive && <Badge tone="danger">Restricted</Badge>} {d.customer_visible && <Badge tone="info">Customer visible</Badge>}</div>
              <div className="truncate text-xs text-muted">{d.original_filename} · {(d.size_bytes / 1024).toFixed(0)} KB · {d.uploaded_by_name ?? "—"} · {dateTime(d.uploaded_at)}</div>
            </div>
            <div className="flex items-center gap-1">
              <StatusBadge status={d.review_status} />
              {can("documents.review") && d.review_status === "pending" && <><Button size="sm" variant="ghost" onClick={() => review(d.id, "approved")}>Approve</Button><Button size="sm" variant="ghost" onClick={() => review(d.id, "rejected")}>Reject</Button></>}
              <a className="rounded p-1.5 hover:bg-surface-2" aria-label={`Download ${d.original_filename}`} href={downloadUrl(`/documents/${d.id}/download`)}><Download className="h-4 w-4" /></a>
            </div>
          </li>
        ))}</ul>
      )}
    </Card>
  );
}

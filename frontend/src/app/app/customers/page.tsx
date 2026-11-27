"use client";

import { Download, Plus, Upload } from "lucide-react";
import { useState } from "react";
import { DataTable } from "@/components/data-table";
import { Alert, Button, Dialog, LinkButton, PageHeader, StatusBadge } from "@/components/ui";
import { api, downloadUrl } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { date } from "@/lib/format";

type Row = { id: string; code: string; display_name: string; customer_type: string; email: string | null; phone: string | null; status: string; country_code: string | null; created_at: string };
type ImportResult = { dry_run: boolean; created: number; rows: { row: number; status: string; message: string }[] };

export default function CustomersPage() {
  const { can } = useStaff();
  const [importOpen, setImportOpen] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const runImport = async (dry: boolean) => {
    if (!file) return;
    setBusy(true); setErr(null);
    try {
      const form = new FormData(); form.append("file", file);
      const r = await api<ImportResult>(`/customers/import?dry_run=${dry}`, { form });
      setResult(r);
      if (!dry) setReloadKey((k) => k + 1);
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  return (
    <>
      <PageHeader title="Customers" crumbs={[{ label: "Sales" }, { label: "Customers" }]}
        actions={<>
          {can("customers.export") && <a className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border bg-surface px-3 text-sm hover:bg-surface-2" href={downloadUrl("/customers/export")}><Download className="h-4 w-4" /> Export CSV</a>}
          {can("customers.manage") && <Button variant="secondary" onClick={() => { setImportOpen(true); setResult(null); }}><Upload className="h-4 w-4" /> Import</Button>}
          {can("customers.manage") && <LinkButton href="/app/customers/new"><Plus className="h-4 w-4" /> New customer</LinkButton>}
        </>} />
      <DataTable<Row> endpoint="/customers" reloadKey={reloadKey} searchPlaceholder="Search by code, name, email or phone" rowHref={(r) => `/app/customers/${r.id}`}
        filters={[{ name: "status", label: "Status", options: ["prospect", "active", "on_hold", "inactive"].map((s) => ({ value: s, label: s.replace("_", " ") })) }]}
        emptyTitle="No customers found" emptyText="Create a customer or adjust the search."
        columns={[
          { key: "code", header: "Code", sort: "code", render: (r) => <span className="font-medium">{r.code}</span> },
          { key: "name", header: "Name", sort: "display_name", render: (r) => <><div>{r.display_name}</div><div className="text-xs text-muted capitalize">{r.customer_type}</div></> },
          { key: "contact", header: "Contact", mobileHidden: true, render: (r) => <><div>{r.email ?? "—"}</div><div className="text-xs text-muted">{r.phone}</div></> },
          { key: "country", header: "Country", mobileHidden: true, render: (r) => r.country_code ?? "—" },
          { key: "status", header: "Status", sort: "status", render: (r) => <StatusBadge status={r.status} /> },
          { key: "created", header: "Created", sort: "created_at", mobileHidden: true, render: (r) => date(r.created_at) },
        ]} />
      <Dialog open={importOpen} onClose={() => setImportOpen(false)} title="Import customers from CSV" wide
        footer={<><Button variant="secondary" onClick={() => runImport(true)} loading={busy} disabled={!file}>Validate (dry run)</Button>
          <Button onClick={() => runImport(false)} loading={busy} disabled={!file || !result?.dry_run}>Import valid rows</Button></>}>
        <p className="mb-3 text-sm text-muted">Required columns: <code>customer_type</code> (individual/company), <code>display_name</code>. Optional: legal_name, primary_contact_name, email, phone, country_code, preferred_currency, status, category. Duplicates are skipped. Max 2 MB / 2000 rows.</p>
        <input type="file" accept=".csv,text/csv" aria-label="CSV file" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null); }} />
        {err && <div className="mt-3"><Alert tone="danger">{err}</Alert></div>}
        {result && (
          <div className="mt-3">
            <Alert tone={result.dry_run ? "info" : "success"}>{result.dry_run ? `Validation: ${result.rows.filter((r) => r.status === "valid").length} valid, ${result.rows.filter((r) => r.status !== "valid").length} skipped.` : `Created ${result.created} customers.`}</Alert>
            <ul className="mt-2 max-h-56 overflow-y-auto text-xs">{result.rows.filter((r) => r.status !== "valid" && r.status !== "created").map((r) => <li key={r.row}>Row {r.row}: {r.status} — {r.message}</li>)}</ul>
          </div>
        )}
      </Dialog>
    </>
  );
}

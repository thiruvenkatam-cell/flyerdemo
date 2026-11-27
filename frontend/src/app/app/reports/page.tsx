"use client";

import { Download } from "lucide-react";
import { useState } from "react";
import { Alert, Button, Card, EmptyState, ErrorBox, Field, Input, PageHeader, Select, Spinner } from "@/components/ui";
import { downloadUrl, qs } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { todayISO } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type R = { name: string; title: string };
type Out = { title: string; columns: string[]; rows: (string | number | boolean | null)[][]; truncated: boolean };

export default function Reports() {
  const { can } = useStaff();
  const { data: list } = useApi<R[]>("/reports");
  const [name, setName] = useState("");
  const [from, setFrom] = useState(todayISO(-29));
  const [to, setTo] = useState(todayISO());
  const [run, setRun] = useState<string | null>(null);
  const { data, error, loading } = useApi<Out>(run);
  const params = qs({ from, to });
  return (
    <>
      <PageHeader title="Reports & Analytics" crumbs={[{ label: "Reports" }]} subtitle="Server-side aggregation on live data. Exports respect your permissions and are recorded in the audit log." />
      <Card>
        <div className="flex flex-wrap items-end gap-2">
          <Field label="Report"><Select value={name} onChange={(e) => setName(e.target.value)} className="min-w-64"><option value="">Choose a report…</option>{list?.map((r) => <option key={r.name} value={r.name}>{r.title}</option>)}</Select></Field>
          <Field label="From"><Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
          <Field label="To"><Input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></Field>
          <Button disabled={!name} onClick={() => setRun(`/reports/${name}${params}`)}>Run</Button>
          {name && can("reports.export") && <>
            <a className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border bg-surface px-3 text-sm hover:bg-surface-2" href={downloadUrl(`/reports/${name}${qs({ from, to, format: "csv" })}`)}><Download className="h-4 w-4" /> CSV</a>
            <a className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border bg-surface px-3 text-sm hover:bg-surface-2" href={downloadUrl(`/reports/${name}${qs({ from, to, format: "xlsx" })}`)}><Download className="h-4 w-4" /> Excel</a>
          </>}
        </div>
      </Card>
      <div className="mt-4">
        {!run ? <Card><EmptyState title="Choose a report and date range" /></Card> : error ? <ErrorBox error={error} /> : loading || !data ? <Spinner /> : (
          <Card title={data.title} bodyClassName="p-0">
            {data.truncated && <div className="p-3"><Alert tone="warning">Showing the first 5,000 rows. Export for the full dataset.</Alert></div>}
            {data.rows.length === 0 ? <EmptyState title="No data for this period" /> : (
              <div className="max-h-[65vh] overflow-auto"><table className="w-full text-sm"><thead className="sticky top-0"><tr className="bg-surface-2 text-left text-xs text-muted">{data.columns.map((c) => <th key={c} className="px-3 py-2 font-medium">{c.replace(/_/g, " ")}</th>)}</tr></thead>
                <tbody>{data.rows.map((r, i) => <tr key={i} className="border-t border-border">{r.map((c, j) => <td key={j} className="tabular whitespace-nowrap px-3 py-1.5">{c === null ? "—" : String(c)}</td>)}</tr>)}</tbody></table></div>
            )}
          </Card>
        )}
      </div>
    </>
  );
}

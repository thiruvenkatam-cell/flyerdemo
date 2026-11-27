"use client";

import { useState } from "react";
import { Alert, Button, Card, Input, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";

type Ans = { enabled: boolean; message?: string; intent?: string | null; provider?: string; title?: string; columns?: string[]; rows?: (string | number | null)[][]; error?: string; draft?: string; requires_confirmation?: boolean };
const EXAMPLES = ["Which shipments to Colombo are delayed?", "Which shipments have no tracking update?", "Which customers have overdue invoices?", "Which customs documents are missing?", "Summarise open claims"];

export default function Assistant() {
  const [q, setQ] = useState("");
  const [a, setA] = useState<Ans | null>(null);
  const [busy, setBusy] = useState(false);
  const ask = async (question: string) => {
    setBusy(true);
    try { setA(await api<Ans>("/assistant/query", { body: { question } })); } catch (e) { setA({ enabled: true, error: (e as Error).message }); } finally { setBusy(false); }
  };
  return (
    <>
      <PageHeader title="Operations Assistant" subtitle="Read-only answers from live data, limited to what your role may see. It never changes records or sends messages." />
      <Card>
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (q.trim()) ask(q); }}>
          <Input aria-label="Question" placeholder="Ask about delays, missing documents, overdue invoices…" value={q} onChange={(e) => setQ(e.target.value)} />
          <Button type="submit" loading={busy}>Ask</Button>
        </form>
        <div className="mt-3 flex flex-wrap gap-2">{EXAMPLES.map((x) => <button key={x} className="rounded-full border border-border px-3 py-1 text-xs hover:bg-surface-2" onClick={() => { setQ(x); ask(x); }}>{x}</button>)}</div>
      </Card>
      {a && <div className="mt-4">
        {!a.enabled ? <Alert tone="info">{a.message}</Alert> : a.error ? <Alert tone="warning">{a.error}</Alert> : a.message ? <Alert tone="info">{a.message}</Alert> : a.draft ? (
          <Card title={a.title}><pre className="whitespace-pre-wrap font-sans text-sm">{a.draft}</pre><p className="mt-2 text-xs text-muted">Copy into a ticket reply or notification after review. Nothing was sent.</p></Card>
        ) : (
          <Card title={a.title} bodyClassName="p-0" actions={<span className="text-xs text-muted">{a.provider}</span>}>
            {(a.rows?.length ?? 0) === 0 ? <p className="p-4 text-sm text-muted">No matching records.</p> : (
              <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="bg-surface-2 text-left text-xs text-muted">{a.columns?.map((c) => <th key={c} className="px-3 py-2">{c.replace(/_/g, " ")}</th>)}</tr></thead>
                <tbody>{a.rows?.map((r, i) => <tr key={i} className="border-t border-border">{r.map((c, j) => <td key={j} className="px-3 py-1.5">{c ?? "—"}</td>)}</tr>)}</tbody></table></div>
            )}
          </Card>
        )}
      </div>}
    </>
  );
}

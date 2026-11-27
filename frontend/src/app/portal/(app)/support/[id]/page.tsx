"use client";

import { use, useState } from "react";
import { Avatar, Button, Card, ErrorBox, PageHeader, Spinner, StatusBadge, Textarea, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { dateTime, humanize } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type T = { id: string; reference: string; subject: string; category: string; status: string; description: string; created_at: string; resolution: string | null;
  messages: { body: string; created_at: string; from_customer: boolean; author: string; staff_first_name: string | null }[] };

export default function Ticket({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const toast = useToast();
  const { data: t, error, loading, reload } = useApi<T>(`/portal/tickets/${id}`);
  const [msg, setMsg] = useState("");
  if (error) return <ErrorBox error={error} />;
  if (loading || !t) return <Spinner />;
  return (
    <>
      <PageHeader title={t.subject} subtitle={`${t.reference} · ${humanize(t.category)}`} crumbs={[{ label: "Support", href: "/portal/support" }, { label: t.reference }]} actions={<StatusBadge status={t.status} />} />
      <Card>
        <div className="mb-3 rounded-md bg-surface-2 p-3 text-sm"><p className="mb-1 text-xs text-muted">You · {dateTime(t.created_at)}</p><p className="whitespace-pre-wrap">{t.description}</p></div>
        <ul className="grid gap-2">{t.messages.map((m, i) => (
          <li key={i} className={`flex gap-3 ${m.from_customer ? "flex-row-reverse" : ""}`}>
            <Avatar name={m.from_customer ? m.author : `Flyer ${m.staff_first_name ?? "Support"}`} size="sm" />
            <div className={`max-w-[85%] rounded-xl border p-3 text-sm ${m.from_customer ? "border-border bg-surface" : "border-brand/20 bg-brand-50"}`}>
              <p className="mb-1 text-xs text-muted">{m.from_customer ? m.author : `Flyer Support${m.staff_first_name ? ` (${m.staff_first_name})` : ""}`} · {dateTime(m.created_at)}</p><p className="whitespace-pre-wrap">{m.body}</p>
            </div></li>
        ))}</ul>
        {t.resolution && <p className="mt-3 rounded-md bg-success-bg p-3 text-sm text-success">Resolution: {t.resolution}</p>}
        {t.status !== "closed" && <div className="mt-4 grid gap-2">
          <Textarea aria-label="Your reply" placeholder="Write a reply" value={msg} onChange={(e) => setMsg(e.target.value)} />
          <div><Button disabled={!msg.trim()} onClick={async () => { await api(`/portal/tickets/${id}/messages`, { body: { body: msg } }); setMsg(""); toast("success", "Sent"); reload(); }}>Send reply</Button></div>
        </div>}
      </Card>
    </>
  );
}

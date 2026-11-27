"use client";

import { DataTable } from "@/components/data-table";
import { PageHeader } from "@/components/ui";
import { dateTime } from "@/lib/format";

type A = { id: number; at: string; actor_type: string; actor_label: string | null; action: string; entity_type: string | null; entity_id: string | null; summary: string | null; before: object | null; after: object | null; ip: string | null; request_id: string | null };

export default function Audit() {
  return (
    <>
      <PageHeader title="Audit Logs" crumbs={[{ label: "Administration" }, { label: "Audit" }]} subtitle="Append-only record of sign-ins, permission changes, status changes, financial adjustments, documents, exports and configuration." />
      <DataTable<A> endpoint="/audit-logs" searchPlaceholder="Search summary or user"
        filters={[{ name: "entity_type", label: "Record type", options: ["customer", "lead", "quotation", "booking", "shipment", "invoice", "payment", "claim", "ticket", "document", "user", "role", "system_setting", "staff", "portal", "report"].map((x) => ({ value: x, label: x.replace("_", " ") })) }]}
        columns={[
          { key: "at", header: "When", render: (r) => <span className="whitespace-nowrap">{dateTime(r.at)}</span> },
          { key: "who", header: "Actor", render: (r) => <><div>{r.actor_label ?? r.actor_type}</div><div className="text-xs text-muted">{r.actor_type}{r.ip ? ` · ${r.ip}` : ""}</div></> },
          { key: "what", header: "Action", render: (r) => <><code className="text-xs">{r.action}</code><div className="text-sm">{r.summary}</div>
            {(r.before || r.after) && <details className="text-xs"><summary className="cursor-pointer text-brand">Changes</summary><pre className="mt-1 max-w-xl overflow-x-auto rounded bg-surface-2 p-2">{JSON.stringify({ before: r.before, after: r.after }, null, 2)}</pre></details>}</> },
          { key: "ent", header: "Record", mobileHidden: true, render: (r) => <span className="text-xs">{r.entity_type} {r.entity_id?.slice(0, 8)}</span> },
        ]} />
    </>
  );
}

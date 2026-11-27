"use client";

import { use } from "react";
import { Logo, ThemeToggle } from "@/components/brand";
import { Alert, Card, KV, LinkButton, Spinner, StatusBadge } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { date, dateTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type Track = { tracking_number: string; status: string; status_category: string; origin: string; destination: string; estimated_delivery_from: string | null; estimated_delivery_to: string | null; estimate_note: string; delivered_at: string | null; package_count: number; events?: { time: string; status: string | null; location: string | null }[] };

export default function TrackPage({ params }: { params: Promise<{ tn: string }> }) {
  const { tn } = use(params);
  const { data, error, loading } = useApi<Track>(`/public/track/${encodeURIComponent(tn)}`);
  return (
    <div className="min-h-screen">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-3xl items-center justify-between px-4 py-3"><Logo /><ThemeToggle /></div>
      </header>
      <main className="mx-auto max-w-3xl px-4 py-6">
        <h1 className="mb-4 text-xl font-semibold">Tracking {tn}</h1>
        {loading ? <Spinner /> : error ? (
          <Alert tone={error instanceof ApiError && error.status === 429 ? "warning" : "danger"} title={error instanceof ApiError && error.status === 404 ? "Tracking number not found" : "Unable to load tracking"}>
            {error instanceof ApiError && error.status === 404 ? "Check the number and try again. Tracking numbers start with FW and have 12 characters." : error.message}
          </Alert>
        ) : data && (
          <div className="grid gap-4">
            <Card>
              <div className="mb-3 flex flex-wrap items-center gap-2"><StatusBadge status={data.delivered_at ? "delivered" : data.status_category} label={data.status} /></div>
              <KV items={[["From", data.origin], ["To", data.destination], ["Pieces", data.package_count],
                [data.delivered_at ? "Delivered" : "Estimated delivery", data.delivered_at ? dateTime(data.delivered_at) : data.estimated_delivery_to ? `${date(data.estimated_delivery_from)} – ${date(data.estimated_delivery_to)}` : "To be confirmed"]]} />
              {!data.delivered_at && <p className="mt-3 text-xs text-muted">{data.estimate_note}</p>}
            </Card>
            {data.events && (
              <Card title="History">
                <ol className="relative ml-2 border-l border-border">
                  {data.events.map((e, i) => (
                    <li key={i} className="mb-4 ml-4">
                      <span className="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full border-2 border-surface bg-brand" aria-hidden />
                      <p className="text-sm font-medium">{e.status || "Update"}</p>
                      <p className="text-xs text-muted">{dateTime(e.time)}{e.location ? ` · ${e.location}` : ""}</p>
                    </li>
                  ))}
                </ol>
              </Card>
            )}
            <LinkButton href="/portal/login" variant="secondary">Sign in for documents and support</LinkButton>
          </div>
        )}
      </main>
    </div>
  );
}

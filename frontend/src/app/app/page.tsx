"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, EmptyState, ErrorBox, Field, Input, PageHeader, Spinner, Stat, StatusBadge, Tabs } from "@/components/ui";
import { qs } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { dateTime, humanize, moneyMap, todayISO } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const PALETTE = ["#2b3b87", "#4f6bd8", "#0f9488", "#d97706", "#be123c", "#7c3aed", "#0369a1", "#65a30d", "#a16207", "#475569"];

type Mgmt = {
  bookings_confirmed: number; in_transit: number; awaiting_pickup: number; customs_hold: number; stale_tracking: number; approaching_eta: number;
  eta_exceeded: number; delivered: number; open_claims: number; open_tickets: number;
  volume_by_destination: { country: string; city: string; count: number }[];
  status_distribution: { status: string; label: string; count: number }[];
  carrier_performance: { carrier: string; delivered: number; on_time: number; with_estimate: number; on_time_rate: number | null; exceptions: number }[];
  invoiced_revenue?: Record<string, string>; collected_payments?: Record<string, string>;
  receivables?: { outstanding: Record<string, string>; overdue: Record<string, string>; overdue_count: number };
  recorded_costs?: Record<string, string>;
  contribution_margin?: { by_currency: Record<string, string>; shipments_included: number; excluded_missing_cost: number; excluded_missing_revenue: number; excluded_mixed_currency: number; definition: string };
  recent_activity: { at: string; actor: string; action: string; summary: string }[] | null;
};

function Management({ from, to }: { from: string; to: string }) {
  const { data, error, loading } = useApi<Mgmt>(`/dashboard/management${qs({ from, to })}`);
  if (error) return <ErrorBox error={error} />;
  if (loading || !data) return <Spinner />;
  return (
    <div className="grid gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Bookings confirmed" value={data.bookings_confirmed} hint="in period" href="/app/bookings" />
        <Stat label="In transit" value={data.in_transit} hint="now" href="/app/shipments" />
        <Stat label="Awaiting pickup" value={data.awaiting_pickup} hint="now" href="/app/pickups" />
        <Stat label="Customs holds" value={data.customs_hold} tone={data.customs_hold ? "danger" : undefined} href="/app/customs" />
        <Stat label="Delivered" value={data.delivered} hint="in period" tone="success" />
        <Stat label="Stale tracking" value={data.stale_tracking} tone={data.stale_tracking ? "warning" : undefined} href="/app/exceptions" />
        <Stat label="ETA within warning window" value={data.approaching_eta} />
        <Stat label="ETA exceeded" value={data.eta_exceeded} tone={data.eta_exceeded ? "danger" : undefined} href="/app/shipments?overdue=1" />
        <Stat label="Open claims" value={data.open_claims} href="/app/claims" />
        <Stat label="Open tickets" value={data.open_tickets} href="/app/tickets" />
      </div>
      {data.invoiced_revenue && (
        <div className="grid gap-3 md:grid-cols-4">
          <Stat label="Invoiced revenue" value={<span className="text-lg">{moneyMap(data.invoiced_revenue)}</span>} hint="Issued invoices dated in period (not cash)" />
          <Stat label="Payments collected" value={<span className="text-lg">{moneyMap(data.collected_payments)}</span>} hint="Payments received in period" />
          <Stat label="Outstanding receivables" value={<span className="text-lg">{moneyMap(data.receivables?.outstanding)}</span>} hint={`${data.receivables?.overdue_count ?? 0} overdue invoices`} />
          {data.recorded_costs && <Stat label="Recorded direct costs" value={<span className="text-lg">{moneyMap(data.recorded_costs)}</span>} hint="Costs incurred in period" />}
        </div>
      )}
      {data.contribution_margin && (
        <Card title="Contribution margin">
          <p className="tabular text-lg font-semibold">{moneyMap(data.contribution_margin.by_currency)}</p>
          <p className="mt-1 text-xs text-muted">{data.contribution_margin.definition} Included {data.contribution_margin.shipments_included} shipments;
            excluded {data.contribution_margin.excluded_missing_cost} missing carrier cost, {data.contribution_margin.excluded_missing_revenue} not yet invoiced,
            {" "}{data.contribution_margin.excluded_mixed_currency} mixed currency. Missing costs are never treated as zero.</p>
        </Card>
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Shipment status (open shipments)">
          {data.status_distribution.length === 0 ? <EmptyState title="No open shipments" /> : (
            <div className="h-64">
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={data.status_distribution} dataKey="count" nameKey="label" innerRadius={55} outerRadius={95} paddingAngle={1}>
                    {data.status_distribution.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
          <ul className="mt-2 grid grid-cols-2 gap-1 text-xs">
            {data.status_distribution.map((s, i) => <li key={s.status} className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: PALETTE[i % PALETTE.length] }} />{s.label}: <b className="tabular">{s.count}</b></li>)}
          </ul>
        </Card>
        <Card title="Volume by destination (period)">
          {data.volume_by_destination.length === 0 ? <EmptyState title="No shipments in this period" /> : (
            <div className="h-72">
              <ResponsiveContainer>
                <BarChart data={data.volume_by_destination.map((d) => ({ name: `${d.city}, ${d.country}`, count: d.count }))} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis type="number" allowDecimals={false} stroke="var(--muted)" fontSize={12} />
                  <YAxis type="category" dataKey="name" width={130} stroke="var(--muted)" fontSize={12} />
                  <Tooltip />
                  <Bar dataKey="count" fill="var(--brand)" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Carrier performance (deliveries in period)" bodyClassName="p-0">
          {data.carrier_performance.length === 0 ? <EmptyState title="No deliveries with a carrier in this period" /> : (
            <table className="w-full text-sm"><thead><tr className="bg-surface-2 text-left text-xs text-muted"><th className="px-3 py-2">Carrier</th><th className="px-3 py-2">Delivered</th><th className="px-3 py-2">On time</th><th className="px-3 py-2">Exceptions</th></tr></thead>
              <tbody>{data.carrier_performance.map((c) => <tr key={c.carrier} className="border-t border-border"><td className="px-3 py-2">{c.carrier}</td><td className="tabular px-3 py-2">{c.delivered}</td>
                <td className="tabular px-3 py-2">{c.on_time_rate === null ? "no estimates" : `${c.on_time_rate}%`}</td><td className="tabular px-3 py-2">{c.exceptions}</td></tr>)}</tbody></table>
          )}
          <p className="px-3 py-2 text-xs text-muted">On time = delivered on or before the latest estimated delivery date.</p>
        </Card>
        <Card title="Recent activity" bodyClassName="p-0">
          {!data.recent_activity ? <p className="p-4 text-sm text-muted">Activity feed requires audit access.</p> : (
            <ul className="divide-y divide-border">{data.recent_activity.map((a, i) => (
              <li key={i} className="px-3 py-2 text-sm"><p className="truncate">{a.summary || humanize(a.action)}</p><p className="text-xs text-muted">{a.actor} · {dateTime(a.at)}</p></li>
            ))}</ul>
          )}
        </Card>
      </div>
    </div>
  );
}

type Ops = { todays_pickups: { id: string; reference: string; shipment_reference: string; status: string; window_start: string | null; window_end: string | null; city: string; assigned_to: string | null }[];
  awaiting_dispatch: number; requiring_documents: number; customs_holds: number; stale_tracking: number; failed_deliveries: number; approaching_eta: number; eta_exceeded: number;
  unassigned_pickups: number; unassigned_exceptions: number; assigned_exceptions: number; pending_booking_requests: number };

function Operations() {
  const { data, error, loading } = useApi<Ops>("/dashboard/operations");
  if (error) return <ErrorBox error={error} />;
  if (loading || !data) return <Spinner />;
  return (
    <div className="grid gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Awaiting dispatch" value={data.awaiting_dispatch} href="/app/shipments" />
        <Stat label="Requiring documents" value={data.requiring_documents} tone={data.requiring_documents ? "warning" : undefined} href="/app/customs" />
        <Stat label="Customs holds" value={data.customs_holds} tone={data.customs_holds ? "danger" : undefined} href="/app/customs" />
        <Stat label="No recent tracking" value={data.stale_tracking} tone={data.stale_tracking ? "warning" : undefined} href="/app/exceptions" />
        <Stat label="Failed deliveries" value={data.failed_deliveries} tone={data.failed_deliveries ? "danger" : undefined} href="/app/exceptions" />
        <Stat label="ETA approaching" value={data.approaching_eta} />
        <Stat label="ETA exceeded" value={data.eta_exceeded} tone={data.eta_exceeded ? "danger" : undefined} />
        <Stat label="Booking requests (portal)" value={data.pending_booking_requests} href="/app/bookings" />
        <Stat label="Unassigned pickups" value={data.unassigned_pickups} tone={data.unassigned_pickups ? "warning" : undefined} href="/app/pickups" />
        <Stat label="Unassigned exceptions" value={data.unassigned_exceptions} href="/app/exceptions" />
        <Stat label="Assigned exceptions" value={data.assigned_exceptions} />
      </div>
      <Card title={`Today's pickups (${data.todays_pickups.length})`} bodyClassName="p-0" actions={<Link className="text-sm text-brand hover:underline" href="/app/pickups">Schedule</Link>}>
        {data.todays_pickups.length === 0 ? <EmptyState title="No pickups scheduled today" /> : (
          <table className="w-full text-sm"><tbody>{data.todays_pickups.map((p) => (
            <tr key={p.id} className="border-t border-border first:border-0"><td className="px-3 py-2 font-medium">{p.reference}</td><td className="px-3 py-2">{p.shipment_reference}</td>
              <td className="px-3 py-2">{p.city}</td><td className="tabular px-3 py-2">{p.window_start ? `${p.window_start.slice(0, 5)}–${p.window_end?.slice(0, 5) ?? ""}` : "Any time"}</td>
              <td className="px-3 py-2">{p.assigned_to ?? <Badge tone="warning">Unassigned</Badge>}</td><td className="px-3 py-2"><StatusBadge status={p.status} /></td></tr>
          ))}</tbody></table>
        )}
      </Card>
    </div>
  );
}

type Sales = { new_enquiries: number; follow_ups_due: number; quotes_pending_approval: number; quotes_awaiting_response: number; quotes_accepted: number; quotes_decided: number;
  conversion_rate: number | null; conversion_definition: string; top_customers: { customer: string; shipments: number }[] };

function SalesDash({ from, to }: { from: string; to: string }) {
  const [mine, setMine] = useState(false);
  const { data, error, loading } = useApi<Sales>(`/dashboard/sales${qs({ from, to, mine: mine || undefined })}`);
  if (error) return <ErrorBox error={error} />;
  if (loading || !data) return <Spinner />;
  return (
    <div className="grid gap-4">
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Only my enquiries and quotations</label>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="New enquiries" value={data.new_enquiries} href="/app/leads" />
        <Stat label="Follow-ups due" value={data.follow_ups_due} tone={data.follow_ups_due ? "warning" : undefined} href="/app/leads?follow_up_due=1" />
        <Stat label="Quotes awaiting approval" value={data.quotes_pending_approval} href="/app/quotations" />
        <Stat label="Quotes awaiting customer" value={data.quotes_awaiting_response} href="/app/quotations" />
        <Stat label="Accepted quotations" value={data.quotes_accepted} tone="success" />
        <Stat label="Conversion rate" value={data.conversion_rate === null ? "—" : `${data.conversion_rate}%`} hint={`${data.quotes_decided} decided quotes`} />
      </div>
      <p className="text-xs text-muted">{data.conversion_definition}</p>
      <Card title="Most active customers (shipments in period)" bodyClassName="p-0">
        {data.top_customers.length === 0 ? <EmptyState title="No shipments in this period" /> : (
          <ul className="divide-y divide-border">{data.top_customers.map((c) => <li key={c.customer} className="flex justify-between px-3 py-2 text-sm"><span>{c.customer}</span><span className="tabular">{c.shipments}</span></li>)}</ul>
        )}
      </Card>
    </div>
  );
}

type Fin = { invoices_by_status: { status: string; currency: string; count: number; total: string }[]; receivables: { outstanding: Record<string, string>; overdue: Record<string, string>; overdue_count: number };
  payments_received: Record<string, string>; unreconciled_payments: number; shipments_missing_carrier_cost: number };

function FinanceDash({ from, to }: { from: string; to: string }) {
  const { data, error, loading } = useApi<Fin>(`/dashboard/finance${qs({ from, to })}`);
  if (error) return <ErrorBox error={error} />;
  if (loading || !data) return <Spinner />;
  return (
    <div className="grid gap-4">
      <div className="grid gap-3 md:grid-cols-3">
        <Stat label="Outstanding receivables" value={<span className="text-lg">{moneyMap(data.receivables.outstanding)}</span>} href="/app/invoices" />
        <Stat label="Overdue" value={<span className="text-lg">{moneyMap(data.receivables.overdue)}</span>} hint={`${data.receivables.overdue_count} invoices`} tone={data.receivables.overdue_count ? "danger" : undefined} href="/app/invoices?overdue=1" />
        <Stat label="Payments received (period)" value={<span className="text-lg">{moneyMap(data.payments_received)}</span>} />
        <Stat label="Unreconciled payments" value={data.unreconciled_payments} tone={data.unreconciled_payments ? "warning" : undefined} href="/app/invoices?tab=payments" />
        <Stat label="Completed shipments missing carrier cost" value={data.shipments_missing_carrier_cost} tone={data.shipments_missing_carrier_cost ? "warning" : undefined} />
      </div>
      <Card title="Invoices by status" bodyClassName="p-0">
        {data.invoices_by_status.length === 0 ? <EmptyState title="No invoices yet" /> : (
          <table className="w-full text-sm"><thead><tr className="bg-surface-2 text-left text-xs text-muted"><th className="px-3 py-2">Status</th><th className="px-3 py-2">Currency</th><th className="px-3 py-2">Count</th><th className="px-3 py-2 text-right">Total</th></tr></thead>
            <tbody>{data.invoices_by_status.map((r) => <tr key={r.status + r.currency} className="border-t border-border"><td className="px-3 py-2"><StatusBadge status={r.status} /></td><td className="px-3 py-2">{r.currency}</td><td className="tabular px-3 py-2">{r.count}</td><td className="tabular px-3 py-2 text-right">{moneyMap({ [r.currency]: r.total })}</td></tr>)}</tbody></table>
        )}
      </Card>
    </div>
  );
}

export default function Overview() {
  const { can, user } = useStaff();
  const tabs = useMemo(() => [
    { id: "management", label: "Management", hidden: !can("dashboard.management") },
    { id: "operations", label: "Operations", hidden: !can("dashboard.operations") },
    { id: "sales", label: "Sales", hidden: !can("dashboard.sales") },
    { id: "finance", label: "Finance", hidden: !can("dashboard.finance") },
  ], [can]);
  const first = tabs.find((t) => !t.hidden)?.id;
  const [tab, setTab] = useState(first || "");
  useEffect(() => { if (!tab && first) setTab(first); }, [first, tab]);
  const [from, setFrom] = useState(todayISO(-29));
  const [to, setTo] = useState(todayISO());
  if (!first) return (
    <>
      <PageHeader title={`Welcome, ${user?.full_name}`} />
      <EmptyState title="No dashboard for your role">{can("tasks.field") ? <Link className="text-brand underline" href="/app/tasks">Open my tasks</Link> : "Use the menu to open your work area."}</EmptyState>
    </>
  );
  return (
    <>
      <PageHeader title="Overview" subtitle="Live figures from the operational database"
        actions={tab !== "operations" && (
          <div className="flex items-end gap-2">
            <Field label="From"><Input type="date" value={from} max={to} onChange={(e) => setFrom(e.target.value)} /></Field>
            <Field label="To"><Input type="date" value={to} min={from} onChange={(e) => setTo(e.target.value)} /></Field>
          </div>
        )} />
      <Tabs tabs={tabs} value={tab} onChange={setTab} />
      {tab === "management" && <Management from={from} to={to} />}
      {tab === "operations" && <Operations />}
      {tab === "sales" && <SalesDash from={from} to={to} />}
      {tab === "finance" && <FinanceDash from={from} to={to} />}
    </>
  );
}

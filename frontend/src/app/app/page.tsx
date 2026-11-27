"use client";

import {
  Activity, Boxes, Globe2, PieChart as PieChartIcon, AlarmClock, BadgeCheck, ClipboardCheck, Clock, Coins, FileText, FileWarning, Hourglass, Inbox, LifeBuoy, PackageCheck, PackageOpen, PackageX, PhoneCall, Plane, ReceiptText, Scale, Send, ShieldAlert, ShieldCheck, ShieldQuestion, Sparkles, ThumbsUp, Timer, TrendingUp, Truck, UserX, Wallet,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, EmptyState, ErrorBox, Field, Input, PageHeader, Spinner, Stat, StatusBadge, Tabs } from "@/components/ui";
import { qs } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { dateTime, humanize, moneyMap, todayISO } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const PALETTE = ["#4f46e5", "#0ea5e9", "#14b8a6", "#f59e0b", "#f43f5e", "#8b5cf6", "#10b981", "#ec4899", "#f97316", "#64748b"];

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
        <Stat icon={ClipboardCheck} accent="blue" label="Bookings confirmed" value={data.bookings_confirmed} hint="in period" href="/app/bookings" />
        <Stat icon={Plane} accent="sky" label="In transit" value={data.in_transit} hint="now" href="/app/shipments" />
        <Stat icon={Truck} accent="violet" label="Awaiting pickup" value={data.awaiting_pickup} hint="now" href="/app/pickups" />
        <Stat icon={FileWarning} accent="amber" label="Customs holds" value={data.customs_hold} tone={data.customs_hold ? "danger" : undefined} href="/app/customs" />
        <Stat icon={PackageCheck} accent="emerald" label="Delivered" value={data.delivered} hint="in period" tone="success" />
        <Stat icon={Clock} accent="orange" label="Stale tracking" value={data.stale_tracking} tone={data.stale_tracking ? "warning" : undefined} href="/app/exceptions" />
        <Stat icon={Timer} accent="yellow" label="ETA within warning window" value={data.approaching_eta} />
        <Stat icon={AlarmClock} accent="rose" label="ETA exceeded" value={data.eta_exceeded} tone={data.eta_exceeded ? "danger" : undefined} href="/app/shipments?overdue=1" />
        <Stat icon={ShieldAlert} accent="red" label="Open claims" value={data.open_claims} href="/app/claims" />
        <Stat icon={LifeBuoy} accent="pink" label="Open tickets" value={data.open_tickets} href="/app/tickets" />
      </div>
      {data.invoiced_revenue && (
        <div className="grid gap-3 md:grid-cols-4">
          <Stat icon={ReceiptText} accent="indigo" label="Invoiced revenue" value={<span className="text-lg">{moneyMap(data.invoiced_revenue)}</span>} hint="Issued invoices dated in period (not cash)" />
          <Stat icon={Wallet} accent="emerald" label="Payments collected" value={<span className="text-lg">{moneyMap(data.collected_payments)}</span>} hint="Payments received in period" />
          <Stat icon={Hourglass} accent="amber" label="Outstanding receivables" value={<span className="text-lg">{moneyMap(data.receivables?.outstanding)}</span>} hint={`${data.receivables?.overdue_count ?? 0} overdue invoices`} />
          {data.recorded_costs && <Stat icon={Coins} accent="slate" label="Recorded direct costs" value={<span className="text-lg">{moneyMap(data.recorded_costs)}</span>} hint="Costs incurred in period" />}
        </div>
      )}
      {data.contribution_margin && (
        <Card icon={TrendingUp} accent="emerald" title="Contribution margin">
          <p className="tabular text-lg font-semibold">{moneyMap(data.contribution_margin.by_currency)}</p>
          <p className="mt-1 text-xs text-muted">{data.contribution_margin.definition} Included {data.contribution_margin.shipments_included} shipments;
            excluded {data.contribution_margin.excluded_missing_cost} missing carrier cost, {data.contribution_margin.excluded_missing_revenue} not yet invoiced,
            {" "}{data.contribution_margin.excluded_mixed_currency} mixed currency. Missing costs are never treated as zero.</p>
        </Card>
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card icon={PieChartIcon} accent="indigo" title="Shipment status (open shipments)">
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
        <Card icon={Globe2} accent="sky" title="Volume by destination (period)">
          {data.volume_by_destination.length === 0 ? <EmptyState title="No shipments in this period" /> : (
            <div className="h-72">
              <ResponsiveContainer>
                <BarChart data={data.volume_by_destination.map((d) => ({ name: `${d.city}, ${d.country}`, count: d.count }))} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis type="number" allowDecimals={false} stroke="var(--muted)" fontSize={12} />
                  <YAxis type="category" dataKey="name" width={130} stroke="var(--muted)" fontSize={12} />
                  <Tooltip />
                  <Bar dataKey="count" radius={[0, 8, 8, 0]}>{data.volume_by_destination.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}</Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card icon={Boxes} accent="cyan" title="Carrier performance (deliveries in period)" bodyClassName="p-0">
          {data.carrier_performance.length === 0 ? <EmptyState title="No deliveries with a carrier in this period" /> : (
            <table className="w-full text-sm"><thead><tr className="bg-surface-2 text-left text-xs text-muted"><th className="px-3 py-2">Carrier</th><th className="px-3 py-2">Delivered</th><th className="px-3 py-2">On time</th><th className="px-3 py-2">Exceptions</th></tr></thead>
              <tbody>{data.carrier_performance.map((c) => <tr key={c.carrier} className="border-t border-border"><td className="px-3 py-2">{c.carrier}</td><td className="tabular px-3 py-2">{c.delivered}</td>
                <td className="tabular px-3 py-2">{c.on_time_rate === null ? "no estimates" : `${c.on_time_rate}%`}</td><td className="tabular px-3 py-2">{c.exceptions}</td></tr>)}</tbody></table>
          )}
          <p className="px-3 py-2 text-xs text-muted">On time = delivered on or before the latest estimated delivery date.</p>
        </Card>
        <Card icon={Activity} accent="violet" title="Recent activity" bodyClassName="p-0">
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
        <Stat icon={PackageOpen} accent="blue" label="Awaiting dispatch" value={data.awaiting_dispatch} href="/app/shipments" />
        <Stat icon={FileText} accent="amber" label="Requiring documents" value={data.requiring_documents} tone={data.requiring_documents ? "warning" : undefined} href="/app/customs" />
        <Stat icon={FileWarning} accent="amber" label="Customs holds" value={data.customs_holds} tone={data.customs_holds ? "danger" : undefined} href="/app/customs" />
        <Stat icon={Clock} accent="orange" label="No recent tracking" value={data.stale_tracking} tone={data.stale_tracking ? "warning" : undefined} href="/app/exceptions" />
        <Stat icon={PackageX} accent="rose" label="Failed deliveries" value={data.failed_deliveries} tone={data.failed_deliveries ? "danger" : undefined} href="/app/exceptions" />
        <Stat icon={Timer} accent="yellow" label="ETA approaching" value={data.approaching_eta} />
        <Stat icon={AlarmClock} accent="rose" label="ETA exceeded" value={data.eta_exceeded} tone={data.eta_exceeded ? "danger" : undefined} />
        <Stat icon={Inbox} accent="violet" label="Booking requests (portal)" value={data.pending_booking_requests} href="/app/bookings" />
        <Stat icon={UserX} accent="orange" label="Unassigned pickups" value={data.unassigned_pickups} tone={data.unassigned_pickups ? "warning" : undefined} href="/app/pickups" />
        <Stat icon={ShieldQuestion} accent="rose" label="Unassigned exceptions" value={data.unassigned_exceptions} href="/app/exceptions" />
        <Stat icon={ShieldCheck} accent="teal" label="Assigned exceptions" value={data.assigned_exceptions} />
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
        <Stat icon={Sparkles} accent="violet" label="New enquiries" value={data.new_enquiries} href="/app/leads" />
        <Stat icon={PhoneCall} accent="orange" label="Follow-ups due" value={data.follow_ups_due} tone={data.follow_ups_due ? "warning" : undefined} href="/app/leads?follow_up_due=1" />
        <Stat icon={BadgeCheck} accent="amber" label="Quotes awaiting approval" value={data.quotes_pending_approval} href="/app/quotations" />
        <Stat icon={Send} accent="sky" label="Quotes awaiting customer" value={data.quotes_awaiting_response} href="/app/quotations" />
        <Stat icon={ThumbsUp} accent="emerald" label="Accepted quotations" value={data.quotes_accepted} tone="success" />
        <Stat icon={TrendingUp} accent="fuchsia" label="Conversion rate" value={data.conversion_rate === null ? "—" : `${data.conversion_rate}%`} hint={`${data.quotes_decided} decided quotes`} />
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
        <Stat icon={Hourglass} accent="amber" label="Outstanding receivables" value={<span className="text-lg">{moneyMap(data.receivables.outstanding)}</span>} href="/app/invoices" />
        <Stat icon={AlarmClock} accent="rose" label="Overdue" value={<span className="text-lg">{moneyMap(data.receivables.overdue)}</span>} hint={`${data.receivables.overdue_count} invoices`} tone={data.receivables.overdue_count ? "danger" : undefined} href="/app/invoices?overdue=1" />
        <Stat icon={Wallet} accent="emerald" label="Payments received (period)" value={<span className="text-lg">{moneyMap(data.payments_received)}</span>} />
        <Stat icon={Scale} accent="amber" label="Unreconciled payments" value={data.unreconciled_payments} tone={data.unreconciled_payments ? "warning" : undefined} href="/app/invoices?tab=payments" />
        <Stat icon={Coins} accent="orange" label="Completed shipments missing carrier cost" value={data.shipments_missing_carrier_cost} tone={data.shipments_missing_carrier_cost ? "warning" : undefined} />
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
  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  return (
    <>
      <section className="brand-gradient animate-in relative mb-6 overflow-hidden rounded-3xl p-6 text-white shadow-pop sm:p-8">
        <div className="pointer-events-none absolute -right-16 -top-16 h-64 w-64 rounded-full bg-sky-400/25 blur-3xl" aria-hidden />
        <div className="pointer-events-none absolute -bottom-20 right-40 h-56 w-56 rounded-full bg-fuchsia-400/20 blur-3xl" aria-hidden />
        <Plane className="pointer-events-none absolute right-8 top-6 h-24 w-24 -rotate-12 text-white/10" aria-hidden />
        <div className="relative flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-sm text-white/70">{new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</p>
            <h1 className="mt-1 text-2xl font-bold sm:text-3xl">{greeting}, {user?.full_name.split(" ")[0]} 👋</h1>
            <p className="mt-1 text-sm text-white/75">Here is what is happening across Flyer Worldwide Express. Every figure is live from the database.</p>
          </div>
          {tab !== "operations" && (
            <div className="flex items-end gap-2 rounded-2xl bg-white/10 p-2 backdrop-blur [&_label]:text-white/80">
              <Field label="From"><Input type="date" value={from} max={to} onChange={(e) => setFrom(e.target.value)} className="h-9 border-white/20 bg-white/95 text-slate-900" /></Field>
              <Field label="To"><Input type="date" value={to} min={from} onChange={(e) => setTo(e.target.value)} className="h-9 border-white/20 bg-white/95 text-slate-900" /></Field>
            </div>
          )}
        </div>
      </section>
      <Tabs tabs={tabs} value={tab} onChange={setTab} />
      {tab === "management" && <Management from={from} to={to} />}
      {tab === "operations" && <Operations />}
      {tab === "sales" && <SalesDash from={from} to={to} />}
      {tab === "finance" && <FinanceDash from={from} to={to} />}
    </>
  );
}

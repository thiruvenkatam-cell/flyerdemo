"use client";

import {
  BarChart3, Bell, Bot, Boxes, ClipboardList, FileCheck2, FileText, Gauge, Handshake, History, LifeBuoy, LogOut, Menu, Package, ReceiptText,
  Settings, ShieldAlert, ShieldCheck, Truck, Users, UserCog, Search, X, MapPinned, ListChecks,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import React, { useEffect, useRef, useState } from "react";
import { Logo, ThemeToggle } from "@/components/brand";
import { Alert, Input, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { StaffAuthProvider, useStaff } from "@/lib/auth";
import { cn } from "@/lib/cn";
import { useDebounced } from "@/lib/hooks";
import { ReferenceProvider } from "@/lib/reference";

type NavItem = { href: string; label: string; icon: React.ComponentType<{ className?: string }>; perms: string[] };
const NAV: { group: string; items: NavItem[] }[] = [
  { group: "", items: [{ href: "/app", label: "Overview", icon: Gauge, perms: ["dashboard.management", "dashboard.operations", "dashboard.sales", "dashboard.finance"] },
    { href: "/app/tasks", label: "My tasks", icon: ListChecks, perms: ["tasks.field"] }] },
  { group: "Sales", items: [
    { href: "/app/customers", label: "Customers", icon: Users, perms: ["customers.view"] },
    { href: "/app/leads", label: "Leads & Enquiries", icon: Handshake, perms: ["leads.view"] },
    { href: "/app/quotations", label: "Quotations", icon: FileText, perms: ["quotations.view"] },
  ] },
  { group: "Operations", items: [
    { href: "/app/bookings", label: "Bookings", icon: ClipboardList, perms: ["bookings.view"] },
    { href: "/app/shipments", label: "Shipments", icon: Package, perms: ["shipments.view"] },
    { href: "/app/pickups", label: "Pickup Management", icon: Truck, perms: ["pickups.view"] },
    { href: "/app/exceptions", label: "Tracking & Exceptions", icon: ShieldAlert, perms: ["exceptions.view"] },
    { href: "/app/customs", label: "Customs & Documents", icon: FileCheck2, perms: ["customs.view"] },
    { href: "/app/delivery", label: "Delivery & POD", icon: MapPinned, perms: ["delivery.manage"] },
    { href: "/app/carriers", label: "Carriers & Partners", icon: Boxes, perms: ["carriers.view"] },
  ] },
  { group: "Finance & Support", items: [
    { href: "/app/invoices", label: "Invoices & Payments", icon: ReceiptText, perms: ["invoices.view", "payments.view"] },
    { href: "/app/tickets", label: "Support Tickets", icon: LifeBuoy, perms: ["tickets.view"] },
    { href: "/app/claims", label: "Claims", icon: ShieldCheck, perms: ["claims.view"] },
    { href: "/app/reports", label: "Reports & Analytics", icon: BarChart3, perms: ["reports.operations", "reports.sales", "reports.finance"] },
    { href: "/app/assistant", label: "Ops Assistant", icon: Bot, perms: ["assistant.use"] },
  ] },
  { group: "Administration", items: [
    { href: "/app/notifications", label: "Notifications", icon: Bell, perms: ["notifications.view"] },
    { href: "/app/users", label: "User Management", icon: UserCog, perms: ["users.view"] },
    { href: "/app/settings", label: "System Settings", icon: Settings, perms: ["settings.view", "ratecards.view"] },
    { href: "/app/audit", label: "Audit Logs", icon: History, perms: ["audit.view"] },
  ] },
];

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { can } = useStaff();
  const path = usePathname();
  return (
    <nav aria-label="Main" className="flex flex-col gap-4 px-2 py-3">
      {NAV.map((g) => {
        const items = g.items.filter((i) => i.perms.some(can));
        if (!items.length) return null;
        return (
          <div key={g.group || "main"}>
            {g.group && <p className="mb-1 px-2 text-[11px] font-semibold uppercase tracking-wider text-muted">{g.group}</p>}
            <ul className="flex flex-col gap-0.5">
              {items.map((i) => {
                const active = i.href === "/app" ? path === "/app" : path.startsWith(i.href);
                return (
                  <li key={i.href}>
                    <Link href={i.href} onClick={onNavigate} aria-current={active ? "page" : undefined}
                      className={cn("flex items-center gap-2.5 rounded-md px-2 py-1.5 text-[13px]", active ? "bg-brand-50 font-medium text-brand" : "text-text hover:bg-surface-2")}>
                      <i.icon className="h-4 w-4 shrink-0" aria-hidden />{i.label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </nav>
  );
}

type Hit = { type: string; id: string; title: string; subtitle: string };
const HIT_HREF: Record<string, string> = { shipment: "/app/shipments/", customer: "/app/customers/", booking: "/app/bookings/", quotation: "/app/quotations/",
  lead: "/app/leads/", invoice: "/app/invoices/", ticket: "/app/tickets/", claim: "/app/claims/" };

function GlobalSearch() {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Hit[] | null>(null);
  const [open, setOpen] = useState(false);
  const dq = useDebounced(q, 250);
  const router = useRouter();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (dq.trim().length < 2) { setHits(null); return; }
    api<Hit[]>(`/search?q=${encodeURIComponent(dq.trim())}`).then(setHits).catch(() => setHits([]));
  }, [dq]);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    const k = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key === "k") { e.preventDefault(); box.current?.querySelector("input")?.focus(); } };
    document.addEventListener("mousedown", h); document.addEventListener("keydown", k);
    return () => { document.removeEventListener("mousedown", h); document.removeEventListener("keydown", k); };
  }, []);
  return (
    <div ref={box} className="relative w-full max-w-md">
      <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted" aria-hidden />
      <Input aria-label="Global search" placeholder="Search shipments, customers, invoices… (Ctrl+K)" className="pl-8" value={q}
        onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} />
      {open && hits && (
        <div className="absolute left-0 right-0 top-10 z-40 max-h-96 overflow-y-auto rounded-md border border-border bg-surface shadow-lg">
          {hits.length === 0 ? <p className="p-3 text-sm text-muted">No matches</p> : hits.map((h) => (
            <button key={`${h.type}-${h.id}`} onClick={() => { setOpen(false); setQ(""); router.push(`${HIT_HREF[h.type]}${h.id}`); }}
              className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm hover:bg-surface-2">
              <span className="min-w-0"><span className="block truncate font-medium">{h.title}</span><span className="block truncate text-xs text-muted">{h.subtitle}</span></span>
              <span className="text-[11px] uppercase text-muted">{h.type}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useStaff();
  const [mobile, setMobile] = useState(false);
  if (loading || !user) return <Spinner label="Checking your session" />;
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 overflow-y-auto border-r border-border bg-surface lg:block">
        <div className="border-b border-border px-4 py-3"><Logo href="/app" /></div>
        <Sidebar />
      </aside>
      {mobile && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal aria-label="Navigation">
          <div className="absolute inset-0 bg-black/40" onClick={() => setMobile(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 overflow-y-auto bg-surface">
            <div className="flex items-center justify-between border-b border-border px-4 py-3"><Logo href="/app" /><button aria-label="Close menu" onClick={() => setMobile(false)}><X className="h-5 w-5" /></button></div>
            <Sidebar onNavigate={() => setMobile(false)} />
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-border bg-surface/95 px-3 py-2 backdrop-blur sm:px-5">
          <button className="rounded p-1.5 hover:bg-surface-2 lg:hidden" aria-label="Open menu" onClick={() => setMobile(true)}><Menu className="h-5 w-5" /></button>
          <GlobalSearch />
          <div className="ml-auto flex items-center gap-1">
            <ThemeToggle />
            <div className="hidden text-right text-xs sm:block">
              <div className="font-medium">{user.full_name}</div>
              <div className="text-muted">{user.roles.map((r) => r.replace("_", " ")).join(", ")}</div>
            </div>
            <button onClick={logout} aria-label="Sign out" className="rounded-md p-2 text-muted hover:bg-surface-2 hover:text-text"><LogOut className="h-4 w-4" /></button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-3 py-5 sm:px-5">
          {user.must_change_password && <div className="mb-4"><Alert tone="warning" title="Please change your temporary password">Use “Change password” in <Link className="underline" href="/app/account">your account</Link>.</Alert></div>}
          {children}
        </main>
      </div>
    </div>
  );
}

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <StaffAuthProvider>
      <ReferenceProvider>
        <Shell>{children}</Shell>
      </ReferenceProvider>
    </StaffAuthProvider>
  );
}

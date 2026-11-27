"use client";

import { ChevronDown, ClipboardList, FileText, Handshake, LifeBuoy, LogOut, Menu, Plus, ReceiptText, Search, UserCircle, Users, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import React, { useEffect, useRef, useState } from "react";
import { Logo, ThemeToggle } from "@/components/brand";
import { Alert, Input, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { StaffAuthProvider, useStaff } from "@/lib/auth";
import { cn } from "@/lib/cn";
import { useDebounced } from "@/lib/hooks";
import { ACCENTS, NAV } from "@/lib/nav";
import { ReferenceProvider } from "@/lib/reference";

function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("");
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { can, user } = useStaff();
  const path = usePathname();
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <nav aria-label="Main" className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto px-3 py-4 [scrollbar-color:rgb(255_255_255/0.2)_transparent] [scrollbar-width:thin]">
        {NAV.map((g) => {
          const items = g.items.filter((i) => i.perms.some(can));
          if (!items.length) return null;
          return (
            <div key={g.group || "main"}>
              {g.group && <p className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-[0.12em] text-white/45">{g.group}</p>}
              <ul className="flex flex-col gap-0.5">
                {items.map((i) => {
                  const active = i.href === "/app" ? path === "/app" : path.startsWith(i.href);
                  return (
                    <li key={i.href}>
                      <Link href={i.href} onClick={onNavigate} aria-current={active ? "page" : undefined} title={i.hint}
                        className={cn("group relative flex items-center gap-3 rounded-xl px-3 py-2 text-[13px] transition-colors",
                          active ? "bg-white/15 font-medium text-white shadow-inner" : "text-white/75 hover:bg-white/8 hover:text-white")}>
                        {active && <span className={cn("absolute left-0 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full", ACCENTS[i.accent].bar)} aria-hidden />}
                        <i.icon className={cn("h-[18px] w-[18px] shrink-0", active ? "text-white" : ACCENTS[i.accent].icon)} aria-hidden />
                        {i.label}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          );
        })}
      </nav>
      {user && (
        <div className="m-3 flex shrink-0 items-center gap-3 rounded-xl bg-white/10 p-3">
          <span className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-sky-400 to-indigo-500 text-xs font-bold text-white">{initials(user.full_name)}</span>
          <div className="min-w-0 text-xs">
            <div className="truncate font-semibold text-white">{user.full_name}</div>
            <div className="truncate capitalize text-white/60">{user.roles.map((r) => r.replace("_", " ")).join(", ")}</div>
          </div>
        </div>
      )}
    </div>
  );
}

type Hit = { type: string; id: string; title: string; subtitle: string };
const HIT_HREF: Record<string, string> = { shipment: "/app/shipments/", customer: "/app/customers/", booking: "/app/bookings/", quotation: "/app/quotations/",
  lead: "/app/leads/", invoice: "/app/invoices/", ticket: "/app/tickets/", claim: "/app/claims/" };
const HIT_TONE: Record<string, string> = { shipment: "bg-indigo-100 text-indigo-700", customer: "bg-sky-100 text-sky-700", booking: "bg-blue-100 text-blue-700",
  quotation: "bg-fuchsia-100 text-fuchsia-700", lead: "bg-violet-100 text-violet-700", invoice: "bg-emerald-100 text-emerald-700", ticket: "bg-pink-100 text-pink-700", claim: "bg-red-100 text-red-700" };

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
    <div ref={box} className="relative w-full max-w-lg">
      <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted" aria-hidden />
      <Input aria-label="Global search" placeholder="Search shipments, customers, invoices…" className="rounded-full bg-surface-2 pl-9 pr-16" value={q}
        onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} />
      <kbd className="pointer-events-none absolute right-3 top-2.5 hidden rounded-md border border-border bg-surface px-1.5 py-0.5 text-[10px] text-muted sm:block">Ctrl K</kbd>
      {open && hits && (
        <div className="animate-in absolute left-0 right-0 top-12 z-40 max-h-96 overflow-y-auto rounded-2xl border border-border bg-surface p-1.5 shadow-pop">
          {hits.length === 0 ? <p className="p-3 text-sm text-muted">No matches for “{dq}”</p> : hits.map((h) => (
            <button key={`${h.type}-${h.id}`} onClick={() => { setOpen(false); setQ(""); router.push(`${HIT_HREF[h.type]}${h.id}`); }}
              className="flex w-full items-center justify-between gap-3 rounded-xl px-3 py-2 text-left text-sm hover:bg-brand-50">
              <span className="min-w-0"><span className="block truncate font-medium">{h.title}</span><span className="block truncate text-xs text-muted">{h.subtitle}</span></span>
              <span className={cn("rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase", HIT_TONE[h.type])}>{h.type}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** One-click shortcuts to the most common creation flows (only those the user may perform). */
function QuickCreate() {
  const { can } = useStaff();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);
  const items = [
    { href: "/app/quotations/new", label: "Quotation", desc: "Price a shipment", icon: FileText, tone: "bg-fuchsia-100 text-fuchsia-700", perm: "quotations.manage" },
    { href: "/app/bookings/new", label: "Booking", desc: "Book a shipment", icon: ClipboardList, tone: "bg-blue-100 text-blue-700", perm: "bookings.manage" },
    { href: "/app/customers/new", label: "Customer", desc: "Add an account", icon: Users, tone: "bg-sky-100 text-sky-700", perm: "customers.manage" },
    { href: "/app/leads", label: "Enquiry", desc: "Log a new lead", icon: Handshake, tone: "bg-violet-100 text-violet-700", perm: "leads.manage" },
    { href: "/app/invoices/new", label: "Invoice", desc: "Bill a customer", icon: ReceiptText, tone: "bg-emerald-100 text-emerald-700", perm: "invoices.manage" },
    { href: "/app/tickets", label: "Support ticket", desc: "Record a request", icon: LifeBuoy, tone: "bg-pink-100 text-pink-700", perm: "tickets.manage" },
  ].filter((i) => can(i.perm));
  if (!items.length) return null;
  return (
    <div ref={box} className="relative">
      <button onClick={() => setOpen(!open)} aria-expanded={open} aria-haspopup="menu"
        className="inline-flex h-10 items-center gap-1.5 rounded-full bg-gradient-to-r from-brand to-blue-600 px-4 text-sm font-medium text-white shadow-md shadow-brand/30 hover:opacity-95">
        <Plus className="h-4 w-4" aria-hidden /><span className="hidden sm:inline">New</span>
      </button>
      {open && (
        <div role="menu" className="animate-in absolute right-0 top-12 z-40 w-72 rounded-2xl border border-border bg-surface p-1.5 shadow-pop">
          {items.map((i) => (
            <Link role="menuitem" key={i.href} href={i.href} onClick={() => setOpen(false)} className="flex items-center gap-3 rounded-xl px-3 py-2.5 hover:bg-brand-50">
              <span className={cn("inline-flex h-9 w-9 items-center justify-center rounded-xl", i.tone)}><i.icon className="h-4 w-4" aria-hidden /></span>
              <span><span className="block text-sm font-medium">{i.label}</span><span className="block text-xs text-muted">{i.desc}</span></span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

function UserMenu() {
  const { user, logout } = useStaff();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);
  if (!user) return null;
  return (
    <div ref={box} className="relative">
      <button onClick={() => setOpen(!open)} aria-expanded={open} aria-haspopup="menu" aria-label="Account menu" className="flex items-center gap-1.5 rounded-full p-1 pr-2 hover:bg-brand-50">
        <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-sky-400 to-indigo-500 text-xs font-bold text-white">{initials(user.full_name)}</span>
        <ChevronDown className="h-4 w-4 text-muted" aria-hidden />
      </button>
      {open && (
        <div role="menu" className="animate-in absolute right-0 top-12 z-40 w-60 rounded-2xl border border-border bg-surface p-1.5 shadow-pop">
          <div className="px-3 py-2"><p className="text-sm font-semibold">{user.full_name}</p><p className="truncate text-xs text-muted">{user.email}</p></div>
          <Link role="menuitem" href="/app/account" onClick={() => setOpen(false)} className="flex items-center gap-2 rounded-xl px-3 py-2 text-sm hover:bg-brand-50"><UserCircle className="h-4 w-4" /> My account</Link>
          <button role="menuitem" onClick={logout} className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-sm text-danger hover:bg-danger-bg"><LogOut className="h-4 w-4" /> Sign out</button>
        </div>
      )}
    </div>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  const { user, loading } = useStaff();
  const [mobile, setMobile] = useState(false);
  if (loading || !user) return <Spinner label="Checking your session" />;
  return (
    <div className="flex min-h-screen">
      <aside className="sidebar-gradient sticky top-0 hidden h-screen w-64 shrink-0 flex-col text-white lg:flex">
        <div className="border-b border-white/10 px-4 py-4"><Logo href="/app" light /></div>
        <Sidebar />
      </aside>
      {mobile && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal aria-label="Navigation">
          <div className="absolute inset-0 bg-black/50 backdrop-blur-sm" onClick={() => setMobile(false)} />
          <aside className="sidebar-gradient animate-in absolute inset-y-0 left-0 flex w-72 flex-col text-white">
            <div className="flex items-center justify-between border-b border-white/10 px-4 py-4"><Logo href="/app" light /><button aria-label="Close menu" onClick={() => setMobile(false)}><X className="h-5 w-5" /></button></div>
            <Sidebar onNavigate={() => setMobile(false)} />
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-border bg-surface/85 px-3 py-2.5 backdrop-blur-md sm:px-6">
          <button className="rounded-lg p-2 hover:bg-brand-50 lg:hidden" aria-label="Open menu" onClick={() => setMobile(true)}><Menu className="h-5 w-5" /></button>
          <GlobalSearch />
          <div className="ml-auto flex items-center gap-1.5">
            <QuickCreate />
            <ThemeToggle />
            <UserMenu />
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1440px] flex-1 px-3 py-6 sm:px-6">
          {user.must_change_password && <div className="mb-5"><Alert tone="warning" title="Please change your temporary password">Go to <Link className="font-medium underline" href="/app/account">My account</Link> to set your own password.</Alert></div>}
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

"use client";

import { FileText, LifeBuoy, LogOut, Package, PlusCircle, ReceiptText, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo, ThemeToggle } from "@/components/brand";
import { Avatar, Spinner } from "@/components/ui";
import { PortalAuthProvider, usePortal } from "@/lib/auth";
import { cn } from "@/lib/cn";
import { ReferenceProvider } from "@/lib/reference";

function Shell({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = usePortal();
  const path = usePathname();
  if (loading || !user) return <Spinner label="Checking your session" />;
  const invoices = user.accounts.some((a) => a.can_view_invoices);
  const book = user.accounts.some((a) => a.can_book);
  const nav = [
    { href: "/portal", label: "Shipments", icon: Package, show: true },
    { href: "/portal/book", label: "Book", icon: PlusCircle, show: book },
    { href: "/portal/quotes", label: "Quotes", icon: FileText, show: true },
    { href: "/portal/invoices", label: "Invoices", icon: ReceiptText, show: invoices },
    { href: "/portal/support", label: "Support", icon: LifeBuoy, show: true },
    { href: "/portal/claims", label: "Claims", icon: ShieldCheck, show: true },
  ].filter((n) => n.show);
  const active = (href: string) => (href === "/portal" ? path === "/portal" || path.startsWith("/portal/shipments") : path.startsWith(href));
  return (
    <div className="min-h-screen pb-16 md:pb-0">
      <header className="sticky top-0 z-30 border-b border-border bg-surface/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-4 py-2.5">
          <Logo href="/portal" compact />
          <div className="min-w-0 text-sm"><div className="truncate font-medium">{user.accounts.map((a) => a.name).join(", ")}</div><div className="truncate text-xs text-muted">{user.full_name}</div></div>
          <nav aria-label="Portal" className="ml-auto hidden items-center gap-1 md:flex">
            {nav.map((n) => <Link key={n.href} href={n.href} aria-current={active(n.href) ? "page" : undefined} className={cn("rounded-full px-3.5 py-2 text-sm transition-colors", active(n.href) ? "bg-brand font-medium text-white shadow-sm dark:text-[#0b1020]" : "text-muted hover:bg-brand-50 hover:text-text")}>{n.label}</Link>)}
          </nav>
          <Link href="/portal/profile" aria-label="Your profile" className="ml-auto rounded-full p-0.5 hover:ring-2 hover:ring-ring/40 md:ml-0"><Avatar name={user.full_name} src={user.avatar_url} size="sm" /></Link>
          <ThemeToggle />
          <button onClick={logout} aria-label="Sign out" className="rounded-md p-2 text-muted hover:bg-surface-2"><LogOut className="h-4 w-4" /></button>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
      <nav aria-label="Portal mobile" className="fixed inset-x-0 bottom-0 z-30 flex border-t border-border bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden">
        {nav.map((n) => <Link key={n.href} href={n.href} className={cn("flex flex-1 flex-col items-center gap-0.5 py-2 text-[11px]", active(n.href) ? "font-semibold text-brand" : "text-muted")}><n.icon className="h-5 w-5" aria-hidden />{n.label}</Link>)}
      </nav>
    </div>
  );
}

export default function PortalLayout({ children }: { children: React.ReactNode }) {
  return <PortalAuthProvider><ReferenceProvider endpoint="/portal/reference"><Shell>{children}</Shell></ReferenceProvider></PortalAuthProvider>;
}

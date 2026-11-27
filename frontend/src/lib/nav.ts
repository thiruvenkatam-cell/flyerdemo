import {
  BarChart3, Bell, Bot, Boxes, ClipboardList, FileCheck2, FileText, Gauge, Handshake, History, LifeBuoy, ListChecks, MapPinned, Package,
  ReceiptText, Settings, ShieldAlert, ShieldCheck, Truck, UserCog, Users, UserCircle, PlusCircle, type LucideIcon,
} from "lucide-react";

/** Each section has its own accent colour so screens are easy to tell apart at a glance.
 *  Class strings are written out in full so Tailwind can see them. */
export type Accent = { tile: string; icon: string; bar: string; soft: string };

export const ACCENTS = {
  indigo: { tile: "bg-indigo-100 text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300", icon: "text-indigo-300", bar: "bg-indigo-500", soft: "from-indigo-500/10" },
  sky: { tile: "bg-sky-100 text-sky-700 dark:bg-sky-500/20 dark:text-sky-300", icon: "text-sky-300", bar: "bg-sky-500", soft: "from-sky-500/10" },
  violet: { tile: "bg-violet-100 text-violet-700 dark:bg-violet-500/20 dark:text-violet-300", icon: "text-violet-300", bar: "bg-violet-500", soft: "from-violet-500/10" },
  fuchsia: { tile: "bg-fuchsia-100 text-fuchsia-700 dark:bg-fuchsia-500/20 dark:text-fuchsia-300", icon: "text-fuchsia-300", bar: "bg-fuchsia-500", soft: "from-fuchsia-500/10" },
  blue: { tile: "bg-blue-100 text-blue-700 dark:bg-blue-500/20 dark:text-blue-300", icon: "text-blue-300", bar: "bg-blue-500", soft: "from-blue-500/10" },
  orange: { tile: "bg-orange-100 text-orange-700 dark:bg-orange-500/20 dark:text-orange-300", icon: "text-orange-300", bar: "bg-orange-500", soft: "from-orange-500/10" },
  rose: { tile: "bg-rose-100 text-rose-700 dark:bg-rose-500/20 dark:text-rose-300", icon: "text-rose-300", bar: "bg-rose-500", soft: "from-rose-500/10" },
  amber: { tile: "bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300", icon: "text-amber-300", bar: "bg-amber-500", soft: "from-amber-500/10" },
  teal: { tile: "bg-teal-100 text-teal-700 dark:bg-teal-500/20 dark:text-teal-300", icon: "text-teal-300", bar: "bg-teal-500", soft: "from-teal-500/10" },
  cyan: { tile: "bg-cyan-100 text-cyan-700 dark:bg-cyan-500/20 dark:text-cyan-300", icon: "text-cyan-300", bar: "bg-cyan-500", soft: "from-cyan-500/10" },
  emerald: { tile: "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300", icon: "text-emerald-300", bar: "bg-emerald-500", soft: "from-emerald-500/10" },
  pink: { tile: "bg-pink-100 text-pink-700 dark:bg-pink-500/20 dark:text-pink-300", icon: "text-pink-300", bar: "bg-pink-500", soft: "from-pink-500/10" },
  red: { tile: "bg-red-100 text-red-700 dark:bg-red-500/20 dark:text-red-300", icon: "text-red-300", bar: "bg-red-500", soft: "from-red-500/10" },
  purple: { tile: "bg-purple-100 text-purple-700 dark:bg-purple-500/20 dark:text-purple-300", icon: "text-purple-300", bar: "bg-purple-500", soft: "from-purple-500/10" },
  yellow: { tile: "bg-yellow-100 text-yellow-700 dark:bg-yellow-500/20 dark:text-yellow-300", icon: "text-yellow-300", bar: "bg-yellow-500", soft: "from-yellow-500/10" },
  slate: { tile: "bg-slate-200 text-slate-700 dark:bg-slate-500/20 dark:text-slate-300", icon: "text-slate-300", bar: "bg-slate-500", soft: "from-slate-500/10" },
} satisfies Record<string, Accent>;
export type AccentName = keyof typeof ACCENTS;

export type NavItem = { href: string; label: string; icon: LucideIcon; perms: string[]; accent: AccentName; hint: string };

export const NAV: { group: string; items: NavItem[] }[] = [
  { group: "", items: [
    { href: "/app", label: "Overview", icon: Gauge, accent: "indigo", hint: "Live picture of the business", perms: ["dashboard.management", "dashboard.operations", "dashboard.sales", "dashboard.finance"] },
    { href: "/app/tasks", label: "My tasks", icon: ListChecks, accent: "orange", hint: "Your pickups and deliveries", perms: ["tasks.field"] },
  ] },
  { group: "Sales", items: [
    { href: "/app/customers", label: "Customers", icon: Users, accent: "sky", hint: "Accounts, contacts and history", perms: ["customers.view"] },
    { href: "/app/leads", label: "Leads & Enquiries", icon: Handshake, accent: "violet", hint: "New business pipeline", perms: ["leads.view"] },
    { href: "/app/quotations", label: "Quotations", icon: FileText, accent: "fuchsia", hint: "Price and send quotes", perms: ["quotations.view"] },
  ] },
  { group: "Operations", items: [
    { href: "/app/bookings", label: "Bookings", icon: ClipboardList, accent: "blue", hint: "Confirm bookings into shipments", perms: ["bookings.view"] },
    { href: "/app/shipments", label: "Shipments", icon: Package, accent: "indigo", hint: "Every parcel on the move", perms: ["shipments.view"] },
    { href: "/app/pickups", label: "Pickup Management", icon: Truck, accent: "orange", hint: "Schedule and assign collections", perms: ["pickups.view"] },
    { href: "/app/exceptions", label: "Tracking & Exceptions", icon: ShieldAlert, accent: "rose", hint: "Problems that need attention", perms: ["exceptions.view"] },
    { href: "/app/customs", label: "Customs & Documents", icon: FileCheck2, accent: "amber", hint: "Paperwork and clearance", perms: ["customs.view"] },
    { href: "/app/delivery", label: "Delivery & POD", icon: MapPinned, accent: "teal", hint: "Last mile and proof of delivery", perms: ["delivery.manage"] },
    { href: "/app/carriers", label: "Carriers & Partners", icon: Boxes, accent: "cyan", hint: "Partners and tracking integrations", perms: ["carriers.view"] },
  ] },
  { group: "Finance & Support", items: [
    { href: "/app/invoices", label: "Invoices & Payments", icon: ReceiptText, accent: "emerald", hint: "Billing and money received", perms: ["invoices.view", "payments.view"] },
    { href: "/app/tickets", label: "Support Tickets", icon: LifeBuoy, accent: "pink", hint: "Customer questions and issues", perms: ["tickets.view"] },
    { href: "/app/claims", label: "Claims", icon: ShieldCheck, accent: "red", hint: "Loss and damage claims", perms: ["claims.view"] },
    { href: "/app/reports", label: "Reports & Analytics", icon: BarChart3, accent: "purple", hint: "Reports and exports", perms: ["reports.operations", "reports.sales", "reports.finance"] },
    { href: "/app/assistant", label: "Ops Assistant", icon: Bot, accent: "violet", hint: "Ask questions about live data", perms: ["assistant.use"] },
  ] },
  { group: "Administration", items: [
    { href: "/app/notifications", label: "Notifications", icon: Bell, accent: "yellow", hint: "Emails sent to customers", perms: ["notifications.view"] },
    { href: "/app/users", label: "User Management", icon: UserCog, accent: "blue", hint: "Staff accounts and roles", perms: ["users.view"] },
    { href: "/app/settings", label: "System Settings", icon: Settings, accent: "slate", hint: "Business rules and configuration", perms: ["settings.view", "ratecards.view"] },
    { href: "/app/audit", label: "Audit Logs", icon: History, accent: "slate", hint: "Who changed what, and when", perms: ["audit.view"] },
  ] },
];

const EXTRA: { prefix: string; icon: LucideIcon; accent: AccentName }[] = [
  { prefix: "/app/account", icon: UserCircle, accent: "slate" },
  { prefix: "/portal/book", icon: PlusCircle, accent: "blue" },
  { prefix: "/portal/quotes", icon: FileText, accent: "fuchsia" },
  { prefix: "/portal/invoices", icon: ReceiptText, accent: "emerald" },
  { prefix: "/portal/support", icon: LifeBuoy, accent: "pink" },
  { prefix: "/portal/claims", icon: ShieldCheck, accent: "red" },
  { prefix: "/portal/profile", icon: UserCircle, accent: "slate" },
  { prefix: "/portal", icon: Package, accent: "indigo" },
];

/** Icon + accent for the page at `path` (used by page headers). */
export function sectionFor(path: string): { icon: LucideIcon; accent: Accent } | null {
  const items = NAV.flatMap((g) => g.items).sort((a, b) => b.href.length - a.href.length);
  const hit = items.find((i) => (i.href === "/app" ? path === "/app" : path.startsWith(i.href)));
  if (hit) return { icon: hit.icon, accent: ACCENTS[hit.accent] };
  const extra = EXTRA.find((e) => path.startsWith(e.prefix));
  return extra ? { icon: extra.icon, accent: ACCENTS[extra.accent] } : null;
}

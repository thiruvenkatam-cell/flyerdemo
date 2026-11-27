"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { AlertCircle, CheckCircle2, ChevronRight, Inbox, Info, Loader2, X, type LucideIcon } from "lucide-react";
import React, { createContext, forwardRef, useCallback, useContext, useEffect, useId, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import { humanize, statusTone, type Tone } from "@/lib/format";
import { ACCENTS, sectionFor, type AccentName } from "@/lib/nav";

/* ---------------- Buttons ---------------- */
type BtnVariant = "primary" | "secondary" | "ghost" | "danger" | "success";
const btn: Record<BtnVariant, string> = {
  primary: "bg-brand text-white shadow-sm hover:bg-brand-600 dark:text-[#0b1020]",
  secondary: "bg-surface border border-border text-text shadow-sm hover:border-ring/50 hover:bg-brand-50",
  ghost: "text-text hover:bg-brand-50",
  danger: "bg-rose-600 text-white shadow-sm hover:bg-rose-700",
  success: "bg-emerald-600 text-white shadow-sm hover:bg-emerald-700",
};
const btnSize = { sm: "h-8 px-3 text-[13px]", md: "h-10 px-4 text-sm" };

export const Button = forwardRef<HTMLButtonElement, React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: BtnVariant; size?: "sm" | "md"; loading?: boolean }>(
  function Button({ variant = "primary", size = "md", loading, className, children, disabled, ...rest }, ref) {
    return (
      <button ref={ref} disabled={disabled || loading}
        className={cn("inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition-all active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100",
          btnSize[size], btn[variant], className)} {...rest}>
        {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
        {children}
      </button>
    );
  },
);

export function LinkButton({ href, variant = "primary", size = "md", className, children }: { href: string; variant?: BtnVariant; size?: "sm" | "md"; className?: string; children: React.ReactNode }) {
  return <Link href={href} className={cn("inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition-all active:scale-[0.98]", btnSize[size], btn[variant], className)}>{children}</Link>;
}

/* ---------------- Form controls ---------------- */
const control = "w-full rounded-lg border border-border bg-surface px-3 text-sm text-text shadow-[inset_0_1px_1px_rgb(0_0_0/0.03)] placeholder:text-muted/80 transition-colors hover:border-ring/40 focus:border-ring focus:outline-none focus:ring-4 focus:ring-ring/15 disabled:cursor-not-allowed disabled:bg-surface-2 disabled:opacity-70 aria-[invalid=true]:border-danger aria-[invalid=true]:ring-danger/15";

export const Input = forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...p }, ref) {
  return <input ref={ref} className={cn(control, "h-10", className)} {...p} />;
});
export const Textarea = forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(function Textarea({ className, ...p }, ref) {
  return <textarea ref={ref} className={cn(control, "min-h-24 py-2", className)} {...p} />;
});
export const Select = forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(function Select({ className, children, ...p }, ref) {
  return <select ref={ref} className={cn(control, "h-10 cursor-pointer pr-8", className)} {...p}>{children}</select>;
});

export function Field({ label, error, hint, children, required, className, htmlFor }: { label: string; error?: string; hint?: string; children: React.ReactNode; required?: boolean; className?: string; htmlFor?: string }) {
  const autoId = useId();
  // Associate the label with a single control child so screen readers announce it.
  let id = htmlFor;
  if (!id && React.isValidElement(children)) {
    const props = children.props as { id?: string };
    id = props.id ?? autoId;
    if (!props.id) children = React.cloneElement(children as React.ReactElement<{ id?: string; "aria-invalid"?: boolean }>, { id, "aria-invalid": error ? true : undefined });
  }
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <label htmlFor={id} className="text-[13px] font-medium text-text">
        {label}
        {required && <span className="text-danger"> *</span>}
      </label>
      {children}
      {error ? <p role="alert" className="flex items-center gap-1 text-xs text-danger"><AlertCircle className="h-3.5 w-3.5" aria-hidden />{error}</p> : hint ? <p className="text-xs text-muted">{hint}</p> : null}
    </div>
  );
}

export function Checkbox({ label, ...p }: React.InputHTMLAttributes<HTMLInputElement> & { label: React.ReactNode }) {
  return (
    <label className="inline-flex cursor-pointer items-start gap-2 text-sm">
      <input type="checkbox" className="mt-0.5 h-4 w-4 cursor-pointer rounded border-border accent-[var(--brand)]" {...p} />
      <span>{label}</span>
    </label>
  );
}

/* ---------------- Layout primitives ---------------- */
export function IconTile({ icon: Icon, accent = "indigo", size = "md" }: { icon: LucideIcon; accent?: AccentName; size?: "sm" | "md" | "lg" }) {
  const s = size === "sm" ? "h-8 w-8 rounded-lg" : size === "lg" ? "h-12 w-12 rounded-2xl" : "h-10 w-10 rounded-xl";
  const i = size === "sm" ? "h-4 w-4" : size === "lg" ? "h-6 w-6" : "h-5 w-5";
  return <span className={cn("inline-flex shrink-0 items-center justify-center", s, ACCENTS[accent].tile)}><Icon className={i} aria-hidden /></span>;
}

export function Card({ title, actions, children, className, bodyClassName, icon, accent }: { title?: React.ReactNode; actions?: React.ReactNode; children: React.ReactNode; className?: string; bodyClassName?: string; icon?: LucideIcon; accent?: AccentName }) {
  return (
    <section className={cn("overflow-hidden rounded-2xl border border-border bg-surface shadow-card", className)}>
      {accent && <div className={cn("h-1", ACCENTS[accent].bar)} />}
      {(title || actions) && (
        <header className="flex items-center justify-between gap-2 border-b border-border/70 px-5 py-3.5">
          <h2 className="flex min-w-0 items-center gap-2.5 text-[15px] font-semibold">{icon && <IconTile icon={icon} accent={accent ?? "indigo"} size="sm" />}<span className="truncate">{title}</span></h2>
          <div className="flex shrink-0 items-center gap-2">{actions}</div>
        </header>
      )}
      <div className={cn("p-5", bodyClassName)}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, subtitle, crumbs, actions }: { title: React.ReactNode; subtitle?: React.ReactNode; crumbs?: { label: string; href?: string }[]; actions?: React.ReactNode }) {
  const path = usePathname();
  const section = sectionFor(path);
  return (
    <div className="animate-in mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex min-w-0 items-start gap-3.5">
        {section && (
          <span className={cn("hidden h-12 w-12 shrink-0 items-center justify-center rounded-2xl sm:inline-flex", section.accent.tile)}><section.icon className="h-6 w-6" aria-hidden /></span>
        )}
        <div className="min-w-0">
          {crumbs && (
            <nav aria-label="Breadcrumb" className="mb-0.5 flex flex-wrap items-center gap-1 text-xs text-muted">
              {crumbs.map((c, i) => (
                <span key={i} className="flex items-center gap-1">
                  {c.href ? <Link className="hover:text-brand hover:underline" href={c.href}>{c.label}</Link> : <span>{c.label}</span>}
                  {i < crumbs.length - 1 && <ChevronRight className="h-3 w-3" aria-hidden />}
                </span>
              ))}
            </nav>
          )}
          <h1 className="truncate text-2xl font-bold tracking-tight">{title}</h1>
          {subtitle && <div className="mt-1 text-sm text-muted">{subtitle}</div>}
        </div>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function KV({ items, cols = 2 }: { items: [string, React.ReactNode][]; cols?: 1 | 2 | 3 }) {
  return (
    <dl className={cn("grid gap-x-6 gap-y-3.5", cols === 1 ? "grid-cols-1" : cols === 2 ? "grid-cols-1 sm:grid-cols-2" : "grid-cols-1 sm:grid-cols-3")}>
      {items.map(([k, v]) => (
        <div key={k} className="min-w-0">
          <dt className="text-[11px] font-medium uppercase tracking-wide text-muted">{k}</dt>
          <dd className="mt-0.5 break-words text-sm">{v ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

/* ---------------- Status ---------------- */
const toneCls: Record<Tone, string> = {
  success: "bg-success-bg text-success",
  warning: "bg-warning-bg text-warning",
  danger: "bg-danger-bg text-danger",
  info: "bg-info-bg text-info",
  neutral: "bg-neutral-bg text-muted",
  brand: "bg-brand-50 text-brand",
  violet: "bg-violet-bg text-violet",
  teal: "bg-teal-bg text-teal",
};
const dotCls: Record<Tone, string> = {
  success: "bg-emerald-500", warning: "bg-amber-500", danger: "bg-rose-500", info: "bg-sky-500", neutral: "bg-slate-400", brand: "bg-indigo-500", violet: "bg-violet-500", teal: "bg-teal-500",
};

export function Badge({ tone = "neutral", children, className, dot }: { tone?: Tone; children: React.ReactNode; className?: string; dot?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium", toneCls[tone], className)}>
      {dot && <span className={cn("h-1.5 w-1.5 rounded-full", dotCls[tone])} aria-hidden />}
      {children}
    </span>
  );
}

export function StatusBadge({ status, label }: { status: string | null | undefined; label?: string }) {
  return <Badge tone={statusTone(status)} dot>{label || humanize(status)}</Badge>;
}

export function Stat({ label, value, hint, tone, href, icon, accent = "indigo" }: { label: string; value: React.ReactNode; hint?: string; tone?: "danger" | "warning" | "success"; href?: string; icon?: LucideIcon; accent?: AccentName }) {
  const body = (
    <div className={cn("group relative h-full overflow-hidden rounded-2xl border border-border bg-surface p-4 shadow-card transition-all",
      href && "hover:-translate-y-0.5 hover:border-ring/40 hover:shadow-pop")}>
      <div className={cn("absolute inset-x-0 top-0 h-0.5", ACCENTS[accent].bar)} aria-hidden />
      <div className="relative flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="text-xs font-medium text-muted">{label}</div>
          <div className={cn("tabular mt-1.5 text-[26px] font-bold leading-tight", tone === "danger" && "text-danger", tone === "warning" && "text-warning", tone === "success" && "text-success")}>{value ?? "—"}</div>
          {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
        </div>
        {icon && <IconTile icon={icon} accent={accent} />}
      </div>
      {href && <ChevronRight className="absolute bottom-3 right-3 h-4 w-4 text-muted opacity-0 transition-opacity group-hover:opacity-100" aria-hidden />}
    </div>
  );
  return href ? <Link href={href} className="block h-full">{body}</Link> : body;
}

/* ---------------- Feedback ---------------- */
export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 py-12 text-sm text-muted">
      <Loader2 className="h-5 w-5 animate-spin text-brand" aria-hidden /> {label}…
    </div>
  );
}

export function EmptyState({ title, children, action, icon: Icon = Inbox }: { title: string; children?: React.ReactNode; action?: React.ReactNode; icon?: LucideIcon }) {
  return (
    <div className="flex flex-col items-center gap-2 px-4 py-12 text-center">
      <span className="mb-1 inline-flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-50 text-brand"><Icon className="h-7 w-7" aria-hidden /></span>
      <p className="text-sm font-semibold">{title}</p>
      {children && <div className="max-w-md text-sm text-muted">{children}</div>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function Alert({ tone = "info", title, children }: { tone?: "info" | "warning" | "danger" | "success"; title?: string; children?: React.ReactNode }) {
  const Icon = tone === "success" ? CheckCircle2 : tone === "info" ? Info : AlertCircle;
  const border = { info: "border-sky-300/60", warning: "border-amber-300/70", danger: "border-rose-300/70", success: "border-emerald-300/70" }[tone];
  return (
    <div role={tone === "danger" ? "alert" : "status"} className={cn("flex gap-2.5 rounded-xl border px-4 py-3 text-sm", toneCls[tone], border)}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <div className="min-w-0">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cn(title && "mt-0.5", "text-text/90")}>{children}</div>}
      </div>
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  const msg = error instanceof Error ? error.message : String(error);
  return <Alert tone="danger" title="Something went wrong">{msg}</Alert>;
}

/* ---------------- Toasts ---------------- */
type Toast = { id: number; tone: "success" | "danger" | "info"; text: string };
const ToastCtx = createContext<(tone: Toast["tone"], text: string) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((tone: Toast["tone"], text: string) => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, tone, text }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), 5000);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div aria-live="polite" className="fixed bottom-20 right-4 z-50 flex w-[min(380px,calc(100vw-2rem))] flex-col gap-2 md:bottom-4">
        {items.map((t) => {
          const Icon = t.tone === "success" ? CheckCircle2 : t.tone === "danger" ? AlertCircle : Info;
          return (
            <div key={t.id} className="animate-in flex items-start gap-3 rounded-xl border border-border bg-surface px-4 py-3 text-sm shadow-pop">
              <span className={cn("mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full", toneCls[t.tone])}><Icon className="h-4 w-4" aria-hidden /></span>
              <span className="flex-1">{t.text}</span>
              <button aria-label="Dismiss" className="text-muted hover:text-text" onClick={() => setItems((x) => x.filter((y) => y.id !== t.id))}><X className="h-4 w-4" /></button>
            </div>
          );
        })}
      </div>
    </ToastCtx.Provider>
  );
}

/* ---------------- Dialog ---------------- */
export function Dialog({ open, onClose, title, children, footer, wide }: { open: boolean; onClose: () => void; title: string; children: React.ReactNode; footer?: React.ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="dlg-title" className={cn("m-auto w-[calc(100vw-2rem)] overflow-hidden rounded-2xl border border-border bg-surface p-0 text-text shadow-pop", wide ? "max-w-3xl" : "max-w-lg")}>
      {open && (
        <div className="flex max-h-[85vh] flex-col">
          <div className="flex items-center justify-between border-b border-border px-5 py-4">
            <h2 id="dlg-title" className="text-base font-semibold">{title}</h2>
            <button aria-label="Close dialog" onClick={onClose} className="rounded-lg p-1.5 text-muted hover:bg-brand-50 hover:text-text"><X className="h-4 w-4" /></button>
          </div>
          <div className="overflow-y-auto px-5 py-5">{children}</div>
          {footer && <div className="flex justify-end gap-2 border-t border-border bg-surface-2 px-5 py-3.5">{footer}</div>}
        </div>
      )}
    </dialog>
  );
}

export function ConfirmDialog({ open, onClose, onConfirm, title, message, confirmLabel = "Confirm", danger, loading, children }: { open: boolean; onClose: () => void; onConfirm: () => void; title: string; message?: React.ReactNode; confirmLabel?: string; danger?: boolean; loading?: boolean; children?: React.ReactNode }) {
  return (
    <Dialog open={open} onClose={onClose} title={title} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant={danger ? "danger" : "primary"} onClick={onConfirm} loading={loading}>{confirmLabel}</Button></>}>
      {message && <p className="text-sm text-muted">{message}</p>}
      {children}
    </Dialog>
  );
}

/* ---------------- Tabs ---------------- */
export function Tabs({ tabs, value, onChange }: { tabs: { id: string; label: React.ReactNode; hidden?: boolean }[]; value: string; onChange: (id: string) => void }) {
  return (
    <div role="tablist" className="mb-5 flex w-full gap-1 overflow-x-auto rounded-xl border border-border bg-surface p-1 shadow-card sm:w-fit">
      {tabs.filter((t) => !t.hidden).map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={cn("whitespace-nowrap rounded-lg px-3.5 py-1.5 text-sm transition-colors",
            value === t.id ? "bg-brand font-medium text-white shadow-sm dark:text-[#0b1020]" : "text-muted hover:bg-brand-50 hover:text-text")}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

/* ---------------- Avatars ---------------- */
// Solid, readable colours; each person always gets the same one (derived from their name).
const AVATAR_COLOURS = ["bg-sky-600", "bg-violet-600", "bg-emerald-600", "bg-amber-600", "bg-rose-600", "bg-indigo-600", "bg-teal-600", "bg-fuchsia-600", "bg-orange-600", "bg-blue-600", "bg-cyan-700", "bg-pink-600"];
const AVATAR_SIZES = { xs: "h-6 w-6 text-[10px]", sm: "h-8 w-8 text-xs", md: "h-10 w-10 text-sm", lg: "h-14 w-14 text-lg", xl: "h-24 w-24 text-3xl" };

export function initialsOf(name: string | null | undefined): string {
  const parts = (name || "?").replace(/\(.*?\)/g, "").trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "?") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

function colourFor(name: string): string {
  let h = 0;
  for (const ch of name.toLowerCase()) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return AVATAR_COLOURS[h % AVATAR_COLOURS.length];
}

export function Avatar({ name, src, size = "md", className }: { name: string | null | undefined; src?: string | null; size?: keyof typeof AVATAR_SIZES; className?: string }) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [src]);
  const label = name || "Unknown";
  if (src && !failed) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={src} alt={label} onError={() => setFailed(true)} className={cn("max-w-none shrink-0 rounded-full object-cover ring-2 ring-surface", AVATAR_SIZES[size], className)} />;
  }
  return (
    <span role="img" aria-label={label} title={label}
      className={cn("inline-flex shrink-0 select-none items-center justify-center rounded-full font-semibold text-white ring-2 ring-surface", AVATAR_SIZES[size], colourFor(label), className)}>
      {initialsOf(label)}
    </span>
  );
}

/** Name with avatar, for "assigned to", authors, owners. */
export function Person({ name, src, size = "xs", sub }: { name: string | null | undefined; src?: string | null; size?: "xs" | "sm"; sub?: React.ReactNode }) {
  if (!name) return <span className="text-muted">—</span>;
  return (
    <span className="inline-flex min-w-0 items-center gap-2">
      <Avatar name={name} src={src} size={size} />
      <span className="min-w-0"><span className="block truncate">{name}</span>{sub && <span className="block truncate text-xs text-muted">{sub}</span>}</span>
    </span>
  );
}

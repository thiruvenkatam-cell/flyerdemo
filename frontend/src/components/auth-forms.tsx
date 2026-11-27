"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { FileCheck2, PackageSearch, Plane, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Logo, ThemeToggle } from "@/components/brand";
import { Alert, Button, Field, Input } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

const loginSchema = z.object({ email: z.string().trim().email("Enter a valid email"), password: z.string().min(1, "Enter your password") });

const POINTS = [
  { icon: PackageSearch, text: "Track every shipment from pickup to delivery" },
  { icon: FileCheck2, text: "Customs documents in one place" },
  { icon: ShieldCheck, text: "Secure, private and fully audited" },
];

export function AuthShell({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <aside className="brand-gradient relative hidden overflow-hidden p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="pointer-events-none absolute -left-20 bottom-0 h-80 w-80 rounded-full bg-sky-400/30 blur-3xl" aria-hidden />
        <div className="pointer-events-none absolute right-0 top-10 h-72 w-72 rounded-full bg-fuchsia-500/25 blur-3xl" aria-hidden />
        <Plane className="pointer-events-none absolute right-12 top-1/3 h-48 w-48 -rotate-12 text-white/10" aria-hidden />
        <Logo light />
        <div className="relative">
          <h2 className="max-w-md text-4xl font-extrabold leading-tight">Moving the world, one parcel at a time.</h2>
          <ul className="mt-8 grid gap-3">
            {POINTS.map((p) => (
              <li key={p.text} className="flex items-center gap-3 text-white/85">
                <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-white/15"><p.icon className="h-4 w-4" aria-hidden /></span>{p.text}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-white/50">Air cargo & express · Shipping · Warehousing · E-commerce</p>
      </aside>
      <div className="flex flex-col">
        <div className="flex justify-end p-3"><ThemeToggle /></div>
        <main className="flex flex-1 items-start justify-center px-4 pt-4 sm:items-center sm:pt-0">
          <div className="animate-in w-full max-w-sm">
            <div className="mb-8 lg:hidden"><Logo /></div>
            <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
            {subtitle && <p className="mt-1.5 text-sm text-muted">{subtitle}</p>}
            <div className="mt-7 rounded-2xl border border-border bg-surface p-6 shadow-card">{children}</div>
          </div>
        </main>
      </div>
    </div>
  );
}

export function LoginForm({ audience }: { audience: "staff" | "portal" }) {
  const router = useRouter();
  const params = useSearchParams();
  const [err, setErr] = useState<string | null>(null);
  const f = useForm<z.infer<typeof loginSchema>>({ resolver: zodResolver(loginSchema) });
  const submit = f.handleSubmit(async (v) => {
    setErr(null);
    try {
      await api(audience === "portal" ? "/portal/auth/login" : "/auth/login", { body: v, noRetry: true });
      const next = params.get("next");
      const safeNext = next && next.startsWith(audience === "portal" ? "/portal" : "/app") && !next.startsWith("//") ? next : null;
      router.replace(safeNext || (audience === "portal" ? "/portal" : "/app"));
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Sign-in failed. Please try again.");
    }
  });
  return (
    <form onSubmit={submit} className="grid gap-3" noValidate>
      {err && <Alert tone="danger">{err}</Alert>}
      <Field label="Email" htmlFor="email" error={f.formState.errors.email?.message}><Input id="email" type="email" autoComplete="username" {...f.register("email")} /></Field>
      <Field label="Password" htmlFor="password" error={f.formState.errors.password?.message}><Input id="password" type="password" autoComplete="current-password" {...f.register("password")} /></Field>
      <Button type="submit" loading={f.formState.isSubmitting} className="mt-1">Sign in</Button>
      <Link href={audience === "portal" ? "/portal/forgot-password" : "/forgot-password"} className="text-center text-sm text-brand hover:underline">Forgot password?</Link>
    </form>
  );
}

export function ForgotForm({ audience }: { audience: "staff" | "portal" }) {
  const [done, setDone] = useState(false);
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return done ? (
    <Alert tone="success">If an account exists for that email, we have sent a reset link. It expires shortly and can be used once.</Alert>
  ) : (
    <form className="grid gap-3" onSubmit={async (e) => {
      e.preventDefault(); setBusy(true); setErr(null);
      try { await api(audience === "portal" ? "/portal/auth/password-reset/request" : "/auth/password-reset/request", { body: { email } }); setDone(true); }
      catch (x) { setErr(x instanceof ApiError ? x.message : "Request failed"); } finally { setBusy(false); }
    }}>
      {err && <Alert tone="danger">{err}</Alert>}
      <Field label="Email" htmlFor="femail"><Input id="femail" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" /></Field>
      <Button type="submit" loading={busy}>Send reset link</Button>
    </form>
  );
}

const pwSchema = z.object({
  password: z.string().min(12, "At least 12 characters").max(128).refine((p) => [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((r) => r.test(p)).length >= 3, "Use at least three of: lowercase, uppercase, digit, symbol"),
  confirm: z.string(),
}).refine((v) => v.password === v.confirm, { message: "Passwords do not match", path: ["confirm"] });

export function SetPasswordForm({ endpoint, tokenField = "token", passwordField = "new_password", doneHref, doneText }: { endpoint: string; tokenField?: string; passwordField?: string; doneHref: string; doneText: string }) {
  const params = useSearchParams();
  const token = params.get("token") || "";
  const [done, setDone] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const f = useForm<z.infer<typeof pwSchema>>({ resolver: zodResolver(pwSchema) });
  if (!token) return <Alert tone="danger">This link is missing its token. Request a new link.</Alert>;
  if (done) return <div className="grid gap-3"><Alert tone="success">{doneText}</Alert><Link className="text-sm text-brand hover:underline" href={doneHref}>Go to sign in</Link></div>;
  return (
    <form className="grid gap-3" noValidate onSubmit={f.handleSubmit(async (v) => {
      setErr(null);
      try { await api(endpoint, { body: { [tokenField]: token, [passwordField]: v.password } }); setDone(true); }
      catch (e) { setErr(e instanceof ApiError ? e.message : "Failed"); }
    })}>
      {err && <Alert tone="danger">{err}</Alert>}
      <Field label="New password" htmlFor="pw" error={f.formState.errors.password?.message} hint="12+ characters; mix of upper/lower case, digits, symbols"><Input id="pw" type="password" autoComplete="new-password" {...f.register("password")} /></Field>
      <Field label="Confirm password" htmlFor="pw2" error={f.formState.errors.confirm?.message}><Input id="pw2" type="password" autoComplete="new-password" {...f.register("confirm")} /></Field>
      <Button type="submit" loading={f.formState.isSubmitting}>Save password</Button>
    </form>
  );
}

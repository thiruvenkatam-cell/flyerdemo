"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Logo, ThemeToggle } from "@/components/brand";
import { Alert, Button, Field, Input } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

const loginSchema = z.object({ email: z.string().trim().email("Enter a valid email"), password: z.string().min(1, "Enter your password") });

export function AuthShell({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <div className="flex justify-end p-3"><ThemeToggle /></div>
      <main className="flex flex-1 items-start justify-center px-4 pt-6 sm:pt-16">
        <div className="w-full max-w-sm rounded-lg border border-border bg-surface p-6">
          <div className="mb-5"><Logo /></div>
          <h1 className="text-lg font-semibold">{title}</h1>
          {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
          <div className="mt-5">{children}</div>
        </div>
      </main>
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

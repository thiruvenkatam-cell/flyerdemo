"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Clock, FileCheck2, Globe2, PackageSearch, Plane, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Logo, ThemeToggle } from "@/components/brand";
import { Alert, Button, Card, Field, Input, Textarea } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

const enquirySchema = z.object({
  contact_name: z.string().trim().min(2, "Enter your name"),
  company_name: z.string().trim().optional(),
  email: z.string().trim().email("Enter a valid email"),
  phone: z.string().trim().regex(/^\+?[0-9 ()-]{6,25}$/, "Enter a valid phone number").optional().or(z.literal("")),
  origin_country: z.string().length(2, "Use a 2-letter country code (e.g. IN)"),
  origin_city: z.string().trim().min(1, "Required"),
  destination_country: z.string().length(2, "Use a 2-letter country code (e.g. LK)"),
  destination_city: z.string().trim().min(1, "Required"),
  approx_weight_kg: z.string().regex(/^\d+(\.\d{1,3})?$/, "Enter weight in kg").optional().or(z.literal("")),
  notes: z.string().max(2000).optional(),
  website: z.string().optional(),
});
type Enquiry = z.infer<typeof enquirySchema>;

const FEATURES = [
  { icon: Globe2, title: "Door-to-door worldwide", text: "Air cargo and express from India to the world.", tone: "bg-sky-100 text-sky-700 dark:bg-sky-500/20 dark:text-sky-300" },
  { icon: FileCheck2, title: "Customs made simple", text: "We tell you exactly which documents are needed.", tone: "bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300" },
  { icon: Clock, title: "Live tracking", text: "Follow every step from pickup to delivery.", tone: "bg-teal-100 text-teal-700 dark:bg-teal-500/20 dark:text-teal-300" },
  { icon: ShieldCheck, title: "Safe & accountable", text: "Proof of delivery and clear claims handling.", tone: "bg-violet-100 text-violet-700 dark:bg-violet-500/20 dark:text-violet-300" },
];

export default function Home() {
  const router = useRouter();
  const [tn, setTn] = useState("");
  const [sent, setSent] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const f = useForm<Enquiry>({ resolver: zodResolver(enquirySchema), defaultValues: { origin_country: "IN", destination_country: "" } });

  const submit = f.handleSubmit(async (v) => {
    setErr(null);
    try {
      const r = await api<{ reference?: string }>("/public/enquiries", {
        body: { ...v, phone: v.phone || null, approx_weight_kg: v.approx_weight_kg || null, origin_country: v.origin_country.toUpperCase(), destination_country: v.destination_country.toUpperCase() },
      });
      setSent(r.reference || "received");
      f.reset();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not send your enquiry. Please try again.");
    }
  });

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-border bg-surface/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <Logo />
          <nav className="flex items-center gap-1 text-sm">
            <Link href="/portal/login" className="rounded-full bg-brand px-4 py-2 font-medium text-white shadow-sm hover:bg-brand-600 dark:text-[#0b1020]">Customer login</Link>
            <Link href="/login" className="hidden rounded-full px-3 py-2 text-muted hover:bg-brand-50 sm:block">Staff</Link>
            <ThemeToggle />
          </nav>
        </div>
      </header>

      <section className="brand-gradient relative overflow-hidden text-white">
        <div className="pointer-events-none absolute -left-24 top-10 h-72 w-72 rounded-full bg-sky-400/30 blur-3xl" aria-hidden />
        <div className="pointer-events-none absolute -right-10 -bottom-24 h-80 w-80 rounded-full bg-fuchsia-500/25 blur-3xl" aria-hidden />
        <Plane className="pointer-events-none absolute right-10 top-10 hidden h-40 w-40 -rotate-12 text-white/10 md:block" aria-hidden />
        <div className="relative mx-auto max-w-6xl px-4 py-14 sm:py-20">
          <p className="mb-3 inline-flex items-center gap-2 rounded-full bg-white/15 px-3 py-1 text-xs font-medium backdrop-blur">Air cargo & express · Shipping · Warehousing · E-commerce</p>
          <h1 className="max-w-2xl text-3xl font-extrabold leading-tight sm:text-5xl">Where is your shipment?</h1>
          <p className="mt-3 max-w-xl text-white/80">Enter the tracking number from your booking confirmation to see where your parcel is right now.</p>
          <form className="mt-7 flex max-w-xl flex-col gap-2 rounded-2xl bg-white/10 p-2 backdrop-blur sm:flex-row" onSubmit={(e) => { e.preventDefault(); const t = tn.trim().toUpperCase(); if (t) router.push(`/track/${encodeURIComponent(t)}`); }}>
            <label htmlFor="tn" className="sr-only">Tracking number</label>
            <input id="tn" placeholder="e.g. FW7K3QH9M2XA" value={tn} onChange={(e) => setTn(e.target.value)} maxLength={20}
              className="h-12 flex-1 rounded-xl border-0 bg-white px-4 text-base text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-4 focus:ring-sky-300/50" />
            <button type="submit" className="inline-flex h-12 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-sky-400 to-cyan-400 px-6 font-semibold text-slate-900 shadow-lg hover:opacity-95">
              <PackageSearch className="h-5 w-5" aria-hidden /> Track
            </button>
          </form>
          <p className="mt-3 text-xs text-white/60">Public tracking shows status, cities and dates only. Sign in to the customer portal for documents, invoices and support.</p>
        </div>
      </section>

      <main className="mx-auto grid max-w-6xl gap-8 px-4 py-10 lg:grid-cols-5">
        <section className="lg:col-span-3">
          <h2 className="text-xl font-bold">Why ship with Flyer</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            {FEATURES.map((x) => (
              <div key={x.title} className="rounded-2xl border border-border bg-surface p-5 shadow-card transition-transform hover:-translate-y-0.5">
                <span className={`inline-flex h-11 w-11 items-center justify-center rounded-xl ${x.tone}`}><x.icon className="h-5 w-5" aria-hidden /></span>
                <p className="mt-3 font-semibold">{x.title}</p>
                <p className="mt-1 text-sm text-muted">{x.text}</p>
              </div>
            ))}
          </div>
          <div className="mt-6 rounded-2xl border border-border bg-gradient-to-r from-indigo-50 to-sky-50 p-5 dark:from-indigo-500/10 dark:to-sky-500/10">
            <p className="font-semibold">Already a customer?</p>
            <p className="mt-1 text-sm text-muted">Book shipments, upload customs documents, download invoices and talk to our team in the customer portal.</p>
            <Link href="/portal/login" className="mt-3 inline-block text-sm font-semibold text-brand hover:underline">Go to the customer portal →</Link>
          </div>
        </section>
        <section className="lg:col-span-2">
          <Card title="Request a free quote" accent="fuchsia">
            {sent ? (
              <Alert tone="success" title="Thank you!">We received your enquiry{sent !== "received" ? ` (${sent})` : ""}. Our team will contact you shortly.</Alert>
            ) : (
              <form onSubmit={submit} className="grid gap-3" noValidate>
                {err && <Alert tone="danger">{err}</Alert>}
                <Field label="Your name" required error={f.formState.errors.contact_name?.message}><Input {...f.register("contact_name")} autoComplete="name" /></Field>
                <Field label="Company"><Input {...f.register("company_name")} autoComplete="organization" /></Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Email" required error={f.formState.errors.email?.message}><Input type="email" {...f.register("email")} autoComplete="email" /></Field>
                  <Field label="Phone" error={f.formState.errors.phone?.message}><Input {...f.register("phone")} autoComplete="tel" /></Field>
                </div>
                <div className="grid grid-cols-3 gap-3">
                  <Field label="From" required error={f.formState.errors.origin_country?.message}><Input {...f.register("origin_country")} maxLength={2} placeholder="IN" /></Field>
                  <Field label="City" required className="col-span-2" error={f.formState.errors.origin_city?.message}><Input {...f.register("origin_city")} placeholder="Chennai" /></Field>
                  <Field label="To" required error={f.formState.errors.destination_country?.message}><Input {...f.register("destination_country")} maxLength={2} placeholder="LK" /></Field>
                  <Field label="City" required className="col-span-2" error={f.formState.errors.destination_city?.message}><Input {...f.register("destination_city")} placeholder="Colombo" /></Field>
                </div>
                <Field label="Approx. weight (kg)" error={f.formState.errors.approx_weight_kg?.message}><Input inputMode="decimal" {...f.register("approx_weight_kg")} /></Field>
                <Field label="What are you sending?"><Textarea {...f.register("notes")} /></Field>
                <input type="text" tabIndex={-1} autoComplete="off" aria-hidden className="hidden" {...f.register("website")} />
                <Button type="submit" loading={f.formState.isSubmitting}>Send enquiry</Button>
              </form>
            )}
          </Card>
        </section>
      </main>
      <footer className="border-t border-border py-6 text-center text-xs text-muted">© Flyer Worldwide Express</footer>
    </div>
  );
}

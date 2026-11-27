"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { PackageSearch } from "lucide-react";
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
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
          <Logo />
          <nav className="flex items-center gap-1 text-sm">
            <Link href="/portal/login" className="rounded-md px-3 py-2 hover:bg-surface-2">Customer login</Link>
            <Link href="/login" className="rounded-md px-3 py-2 text-muted hover:bg-surface-2">Staff</Link>
            <ThemeToggle />
          </nav>
        </div>
      </header>
      <main className="mx-auto grid max-w-5xl gap-6 px-4 py-8 md:grid-cols-5">
        <section className="md:col-span-3">
          <h1 className="text-2xl font-semibold tracking-tight">Track a shipment</h1>
          <p className="mt-1 text-sm text-muted">Enter the tracking number from your booking confirmation.</p>
          <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); const t = tn.trim().toUpperCase(); if (t) router.push(`/track/${encodeURIComponent(t)}`); }}>
            <Input aria-label="Tracking number" placeholder="e.g. FW7K3QH9M2XA" value={tn} onChange={(e) => setTn(e.target.value)} className="h-11 text-base" maxLength={20} />
            <Button className="h-11 px-5" type="submit"><PackageSearch className="h-4 w-4" /> Track</Button>
          </form>
          <p className="mt-3 text-xs text-muted">Public tracking shows status, cities and dates only. Sign in to the customer portal for documents, invoices and support.</p>
        </section>
        <section className="md:col-span-2">
          <Card title="Request a quote">
            {sent ? (
              <Alert tone="success" title="Thank you">We received your enquiry{sent !== "received" ? ` (${sent})` : ""}. Our team will contact you.</Alert>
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
    </div>
  );
}

"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { z } from "zod";
import { apiErrors, blankToNull } from "@/components/form-helpers";
import { CountrySelect, CurrencySelect, UserSelect } from "@/components/pickers";
import { Alert, Button, Card, Checkbox, Field, Input, PageHeader, Select, Textarea, useToast } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useStaff } from "@/lib/auth";

const schema = z.object({
  customer_type: z.enum(["individual", "company"]),
  display_name: z.string().trim().min(1, "Required").max(200),
  legal_name: z.string().max(200).optional(),
  primary_contact_name: z.string().max(150).optional(),
  email: z.string().trim().email("Enter a valid email").optional().or(z.literal("")),
  phone: z.string().trim().regex(/^\+?[0-9 ()-]{6,25}$/, "Enter a valid phone number").optional().or(z.literal("")),
  country_code: z.string().optional(),
  preferred_currency: z.string().length(3),
  status: z.enum(["prospect", "active", "on_hold", "inactive"]),
  category: z.string().max(50).optional(),
  account_owner_id: z.string().optional(),
  email_opt_in: z.boolean(),
  tax_id: z.string().max(50).optional(),
  credit_terms_days: z.string().regex(/^\d{0,3}$/, "Days").optional(),
  credit_limit: z.string().regex(/^(\d+(\.\d{1,2})?)?$/, "Amount").optional(),
  internal_notes: z.string().max(5000).optional(),
});
type Form = z.infer<typeof schema>;
type Dup = { id: string; code: string; name: string; email: string | null; phone: string | null };

export default function NewCustomer() {
  const router = useRouter();
  const toast = useToast();
  const { can, user } = useStaff();
  const [err, setErr] = useState<string | null>(null);
  const [dups, setDups] = useState<Dup[] | null>(null);
  const f = useForm<Form>({ resolver: zodResolver(schema), defaultValues: { customer_type: "individual", preferred_currency: "INR", status: "active", email_opt_in: true, account_owner_id: user?.id, country_code: "IN" } });

  const save = async (v: Form, allowDuplicate = false) => {
    setErr(null);
    const body: Record<string, unknown> = blankToNull({ ...v, allow_duplicate: allowDuplicate });
    if (!can("customers.view_sensitive")) for (const k of ["tax_id", "credit_terms_days", "credit_limit", "internal_notes"]) delete body[k];
    if (!can("credit.manage")) { delete body.credit_limit; delete body.credit_terms_days; }
    if (body.credit_terms_days !== null && body.credit_terms_days !== undefined) body.credit_terms_days = Number(body.credit_terms_days);
    try {
      const c = await api<{ id: string; code: string }>("/customers", { body });
      toast("success", `Customer ${c.code} created`);
      router.push(`/app/customers/${c.id}`);
    } catch (e) {
      if (e instanceof ApiError && e.code === "possible_duplicate") { setDups(e.details as Dup[]); return; }
      const { general, fields } = apiErrors(e);
      Object.entries(fields).forEach(([k, m]) => f.setError(k as keyof Form, { message: m }));
      setErr(general);
    }
  };
  const e = f.formState.errors;

  return (
    <>
      <PageHeader title="New customer" crumbs={[{ label: "Customers", href: "/app/customers" }, { label: "New" }]} />
      <form onSubmit={f.handleSubmit((v) => save(v))} noValidate className="grid max-w-4xl gap-4">
        {err && <Alert tone="danger">{err}</Alert>}
        {dups && (
          <Alert tone="warning" title="Possible duplicate">
            <p>These existing customers look similar:</p>
            <ul className="my-2 list-disc pl-5">{dups.map((d) => <li key={d.id}><Link className="underline" href={`/app/customers/${d.id}`}>{d.code} {d.name}</Link> {d.email} {d.phone}</li>)}</ul>
            <Button type="button" size="sm" variant="secondary" onClick={f.handleSubmit((v) => save(v, true))}>Create anyway</Button>
          </Alert>
        )}
        <Card title="Account">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Type" required><Select {...f.register("customer_type")}><option value="individual">Individual</option><option value="company">Company</option></Select></Field>
            <Field label="Display name" required error={e.display_name?.message}><Input {...f.register("display_name")} /></Field>
            <Field label="Legal / business name" error={e.legal_name?.message}><Input {...f.register("legal_name")} /></Field>
            <Field label="Primary contact"><Input {...f.register("primary_contact_name")} /></Field>
            <Field label="Email" error={e.email?.message}><Input type="email" {...f.register("email")} /></Field>
            <Field label="Phone" error={e.phone?.message}><Input {...f.register("phone")} /></Field>
            <Field label="Country"><Controller control={f.control} name="country_code" render={({ field }) => <CountrySelect aria-label="Country" value={field.value || ""} onChange={field.onChange} />} /></Field>
            <Field label="Preferred currency"><Controller control={f.control} name="preferred_currency" render={({ field }) => <CurrencySelect value={field.value} onChange={field.onChange} />} /></Field>
            <Field label="Status"><Select {...f.register("status")}>{["prospect", "active", "on_hold", "inactive"].map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</Select></Field>
            <Field label="Category"><Input placeholder="e.g. retail, corporate, e-commerce" {...f.register("category")} /></Field>
            <Field label="Account owner"><Controller control={f.control} name="account_owner_id" render={({ field }) => <UserSelect permission="customers.manage" value={field.value || ""} onChange={field.onChange} />} /></Field>
            <div className="flex items-end"><Checkbox label="Email notifications allowed" {...f.register("email_opt_in")} /></div>
          </div>
        </Card>
        {can("customers.view_sensitive") && (
          <Card title="Restricted details">
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="Tax / business ID"><Input {...f.register("tax_id")} /></Field>
              {can("credit.manage") && <Field label="Credit terms (days)" error={e.credit_terms_days?.message}><Input inputMode="numeric" {...f.register("credit_terms_days")} /></Field>}
              {can("credit.manage") && <Field label="Credit limit" error={e.credit_limit?.message}><Input inputMode="decimal" {...f.register("credit_limit")} /></Field>}
              <Field label="Internal notes" className="sm:col-span-3"><Textarea {...f.register("internal_notes")} /></Field>
            </div>
          </Card>
        )}
        <div className="flex gap-2"><Button type="submit" loading={f.formState.isSubmitting}>Create customer</Button><Button type="button" variant="secondary" onClick={() => router.back()}>Cancel</Button></div>
      </form>
    </>
  );
}

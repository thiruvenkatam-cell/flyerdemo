"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { type Customer } from "@/components/pickers";
import { emptyQuote, QuoteForm, quotePayload, type QuoteValues } from "@/components/quote-form";
import { PageHeader, Spinner, useToast } from "@/components/ui";
import { api } from "@/lib/api";

function NewQuote() {
  const sp = useSearchParams();
  const router = useRouter();
  const toast = useToast();
  const [initial, setInitial] = useState<QuoteValues | null>(null);
  useEffect(() => {
    (async () => {
      const v = emptyQuote();
      const cid = sp.get("customer");
      const lid = sp.get("lead");
      if (cid) v.customer = await api<Customer>(`/customers/${cid}`).catch(() => null);
      if (lid) {
        const l = await api<{ origin_country: string | null; origin_city: string | null; destination_country: string | null; destination_city: string | null; parcel_type: string | null }>(`/leads/${lid}`).catch(() => null);
        if (l) Object.assign(v, { lead_id: lid, origin_country: l.origin_country || "IN", origin_city: l.origin_city || "", destination_country: l.destination_country || "", destination_city: l.destination_city || "", contents_description: l.parcel_type || "" });
      }
      setInitial(v);
    })();
  }, [sp]);
  if (!initial) return <Spinner />;
  return (
    <>
      <PageHeader title="New quotation" crumbs={[{ label: "Quotations", href: "/app/quotations" }, { label: "New" }]} />
      <QuoteForm initial={initial} submitLabel="Save draft quotation" onSubmit={async (v) => {
        const q = await api<{ id: string; reference: string }>("/quotations", { body: quotePayload(v) });
        toast("success", `Quotation ${q.reference} saved as draft`);
        router.push(`/app/quotations/${q.id}`);
      }} />
    </>
  );
}

export default function Page() { return <Suspense><NewQuote /></Suspense>; }

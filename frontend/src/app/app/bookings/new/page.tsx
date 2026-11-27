"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { BookingForm, bookingPayload, emptyBooking, type BookingValues } from "@/components/booking-form";
import { type Customer } from "@/components/pickers";
import { Alert, PageHeader, Spinner, useToast } from "@/components/ui";
import { api, newIdempotencyKey } from "@/lib/api";

type Quote = { id: string; status: string; customer_id: string; origin_country: string; origin_city: string | null; origin_postal_code: string | null; destination_country: string; destination_city: string | null;
  destination_postal_code: string | null; service_id: string; shipping_term_id: string | null; contents_description: string | null; currency: string;
  packages: { quantity: number; length_cm: string; width_cm: string; height_cm: string; weight_kg: string }[] };

function NewBooking() {
  const sp = useSearchParams();
  const router = useRouter();
  const toast = useToast();
  const idem = useRef(newIdempotencyKey()); // prevents duplicate submissions on double-click/retry
  const [initial, setInitial] = useState<BookingValues | null>(null);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => {
    (async () => {
      const v = emptyBooking();
      const qid = sp.get("quotation");
      const cid = sp.get("customer");
      if (qid) {
        const q = await api<Quote>(`/quotations/${qid}`);
        if (q.status !== "accepted") setNote(`This quotation is ${q.status}; only accepted quotations can be converted.`);
        v.quotation_id = q.id;
        v.customer = await api<Customer>(`/customers/${q.customer_id}`);
        v.service_id = q.service_id;
        v.shipping_term_id = q.shipping_term_id ?? "";
        v.contents_description = q.contents_description ?? "";
        v.declared_currency = q.currency;
        v.sender.address = { ...v.sender.address, country_code: q.origin_country, city: q.origin_city ?? "", postal_code: q.origin_postal_code ?? "" };
        v.consignee.address = { ...v.consignee.address, country_code: q.destination_country, city: q.destination_city ?? "", postal_code: q.destination_postal_code ?? "" };
        v.packages = q.packages.map((p) => ({ ...p }));
      } else if (cid) {
        v.customer = await api<Customer>(`/customers/${cid}`).catch(() => null);
      }
      if (v.customer) v.sender.name = v.customer.display_name;
      setInitial(v);
    })().catch((e) => setNote((e as Error).message));
  }, [sp]);
  if (!initial) return note ? <Alert tone="danger">{note}</Alert> : <Spinner />;
  return (
    <>
      <PageHeader title="New booking" crumbs={[{ label: "Bookings", href: "/app/bookings" }, { label: "New" }]} />
      {note && <div className="mb-4"><Alert tone="warning">{note}</Alert></div>}
      <BookingForm initial={initial} lockCustomer={!!initial.quotation_id} allowConfirm onSubmit={async (v, confirm) => {
        const b = await api<{ id: string; reference: string; warnings?: string[] }>("/bookings", { body: { ...bookingPayload(v), confirm }, headers: { "Idempotency-Key": idem.current } });
        toast("success", `Booking ${b.reference} ${confirm ? "confirmed" : "saved as draft"}`);
        (b.warnings || []).forEach((w) => toast("info", w));
        router.push(`/app/bookings/${b.id}`);
      }} />
    </>
  );
}

export default function Page() { return <Suspense><NewBooking /></Suspense>; }

"use client";

import React, { createContext, useContext } from "react";
import { useApi } from "@/lib/hooks";

export type Reference = {
  countries: { code: string; name: string; is_origin: boolean; is_destination: boolean; is_active: boolean }[];
  currencies: { code: string; name: string; is_active: boolean }[];
  services: { id: string; code: string; name: string; volumetric_divisor: number; is_active: boolean; default_transit_days_min: number | null; default_transit_days_max: number | null; carrier_id: string | null; description: string | null; min_chargeable_weight_kg: string; weight_rounding_increment_kg: string }[];
  shipping_terms: { id: string; code: string; name: string; duties_payer: string; taxes_payer: string; customer_wording: string; is_active: boolean }[];
  statuses: { code: string; label: string; customer_label: string; category: string; sort_order: number; is_terminal: boolean; is_exception: boolean; customer_visible: boolean; notify_event: string | null; is_active: boolean }[];
  document_types: { code: string; name: string; is_sensitive: boolean; customer_uploadable: boolean; customer_visible: boolean; retention_days: number | null; is_active: boolean }[];
  carriers: { id: string; code: string; name: string; kind: string; is_active: boolean }[];
  claim_policies: { id: string; code: string; name: string; currency: string; is_default: boolean }[];
  tax_rates: { id: string; code: string; name: string; rate_percent: string; is_active: boolean }[];
};

const Ctx = createContext<{ ref: Reference | null; reload: () => void }>({ ref: null, reload: () => {} });

export function ReferenceProvider({ children, endpoint = "/reference" }: { children: React.ReactNode; endpoint?: string }) {
  const { data, reload } = useApi<Reference>(endpoint);
  return <Ctx.Provider value={{ ref: data, reload }}>{children}</Ctx.Provider>;
}

export const useReference = () => useContext(Ctx);

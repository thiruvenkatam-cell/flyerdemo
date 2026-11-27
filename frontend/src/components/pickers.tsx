"use client";

import { Plus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, Page } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import { useReference } from "@/lib/reference";
import { Button, Field, Input, Select } from "./ui";

export type Customer = { id: string; code: string; display_name: string; email: string | null; preferred_currency: string };

/** Searchable customer combobox (server-side search). */
export function CustomerPicker({ value, onChange, label = "Customer", error, required }: { value: Customer | null; onChange: (c: Customer | null) => void; label?: string; error?: string; required?: boolean }) {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<Customer[]>([]);
  const dq = useDebounced(q, 250);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    api<Page<Customer>>(`/customers?page_size=10&q=${encodeURIComponent(dq)}`).then((p) => setItems(p.items)).catch(() => setItems([]));
  }, [dq, open]);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);
  return (
    <Field label={label} error={error} required={required}>
      <div ref={box} className="relative">
        {value && !open ? (
          <button type="button" onClick={() => { setOpen(true); setQ(""); }} className="flex h-9 w-full items-center justify-between rounded-md border border-border bg-surface px-2.5 text-left text-sm">
            <span className="truncate">{value.display_name} <span className="text-muted">({value.code})</span></span><span className="text-xs text-brand">Change</span>
          </button>
        ) : (
          <Input role="combobox" aria-expanded={open} aria-label={label} placeholder="Search by name, code, email or phone" value={q} autoFocus={open && !!value}
            onFocus={() => setOpen(true)} onChange={(e) => { setQ(e.target.value); setOpen(true); }} />
        )}
        {open && (
          <ul role="listbox" className="absolute left-0 right-0 top-10 z-30 max-h-64 overflow-y-auto rounded-md border border-border bg-surface shadow-lg">
            {items.length === 0 ? <li className="px-3 py-2 text-sm text-muted">No customers found</li> : items.map((c) => (
              <li key={c.id} role="option" aria-selected={value?.id === c.id}>
                <button type="button" className="w-full px-3 py-2 text-left text-sm hover:bg-surface-2" onClick={() => { onChange(c); setOpen(false); }}>
                  <span className="font-medium">{c.display_name}</span> <span className="text-xs text-muted">{c.code}{c.email ? ` · ${c.email}` : ""}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Field>
  );
}

export function CountrySelect({ value, onChange, filter, ...rest }: { value: string; onChange: (v: string) => void; filter?: "origin" | "destination"; id?: string; "aria-label"?: string }) {
  const { ref } = useReference();
  const list = (ref?.countries || []).filter((c) => c.is_active && (!filter || (filter === "origin" ? c.is_origin : c.is_destination) || c.code === value));
  return (
    <Select value={value} onChange={(e) => onChange(e.target.value)} {...rest}>
      <option value="">Select country…</option>
      {list.map((c) => <option key={c.code} value={c.code}>{c.name} ({c.code})</option>)}
    </Select>
  );
}

export function CurrencySelect({ value, onChange, id }: { value: string; onChange: (v: string) => void; id?: string }) {
  const { ref } = useReference();
  return (
    <Select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
      {(ref?.currencies || []).filter((c) => c.is_active).map((c) => <option key={c.code} value={c.code}>{c.code} — {c.name}</option>)}
    </Select>
  );
}

export type Pkg = { quantity: number; length_cm: string; width_cm: string; height_cm: string; weight_kg: string; description?: string };
export const emptyPkg = (): Pkg => ({ quantity: 1, length_cm: "", width_cm: "", height_cm: "", weight_kg: "" });

export function PackagesEditor({ value, onChange, errors }: { value: Pkg[]; onChange: (v: Pkg[]) => void; errors?: string }) {
  const set = (i: number, k: keyof Pkg, v: string) => onChange(value.map((p, j) => (j === i ? { ...p, [k]: k === "quantity" ? Number(v) || 1 : v } : p)));
  return (
    <div className="grid gap-2">
      <div className="hidden grid-cols-[70px_1fr_1fr_1fr_1fr_36px] gap-2 text-xs text-muted sm:grid"><span>Qty</span><span>Length cm</span><span>Width cm</span><span>Height cm</span><span>Weight kg (each)</span><span /></div>
      {value.map((p, i) => (
        <div key={i} className="grid grid-cols-2 gap-2 sm:grid-cols-[70px_1fr_1fr_1fr_1fr_36px]">
          <Input aria-label={`Package ${i + 1} quantity`} type="number" min={1} value={p.quantity} onChange={(e) => set(i, "quantity", e.target.value)} />
          <Input aria-label={`Package ${i + 1} length cm`} inputMode="decimal" placeholder="L" value={p.length_cm} onChange={(e) => set(i, "length_cm", e.target.value)} />
          <Input aria-label={`Package ${i + 1} width cm`} inputMode="decimal" placeholder="W" value={p.width_cm} onChange={(e) => set(i, "width_cm", e.target.value)} />
          <Input aria-label={`Package ${i + 1} height cm`} inputMode="decimal" placeholder="H" value={p.height_cm} onChange={(e) => set(i, "height_cm", e.target.value)} />
          <Input aria-label={`Package ${i + 1} weight kg`} inputMode="decimal" placeholder="kg" value={p.weight_kg} onChange={(e) => set(i, "weight_kg", e.target.value)} />
          <Button type="button" variant="ghost" size="sm" aria-label={`Remove package ${i + 1}`} disabled={value.length === 1} onClick={() => onChange(value.filter((_, j) => j !== i))}><Trash2 className="h-4 w-4" /></Button>
        </div>
      ))}
      {errors && <p role="alert" className="text-xs text-danger">{errors}</p>}
      <div><Button type="button" variant="secondary" size="sm" onClick={() => onChange([...value, emptyPkg()])}><Plus className="h-4 w-4" /> Add package</Button></div>
    </div>
  );
}

export function packagesValid(p: Pkg[]): string | undefined {
  const num = (s: string) => /^\d+(\.\d{1,3})?$/.test(s) && Number(s) > 0;
  for (const [i, x] of p.entries()) if (!num(x.length_cm) || !num(x.width_cm) || !num(x.height_cm) || !num(x.weight_kg) || x.quantity < 1) return `Package ${i + 1}: enter positive dimensions and weight`;
  return undefined;
}

export type PartyValue = { name: string; company: string; email: string; phone: string; address: { line1: string; line2: string; city: string; state: string; postal_code: string; country_code: string } };
export const emptyParty = (country = ""): PartyValue => ({ name: "", company: "", email: "", phone: "", address: { line1: "", line2: "", city: "", state: "", postal_code: "", country_code: country } });

export function PartyFields({ title, value, onChange, errors = {} }: { title: string; value: PartyValue; onChange: (v: PartyValue) => void; errors?: Record<string, string> }) {
  const a = value.address;
  const setA = (k: keyof PartyValue["address"], v: string) => onChange({ ...value, address: { ...a, [k]: v } });
  return (
    <fieldset className="grid gap-3 rounded-md border border-border p-3">
      <legend className="px-1 text-sm font-semibold">{title}</legend>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Name" required error={errors.name}><Input value={value.name} onChange={(e) => onChange({ ...value, name: e.target.value })} /></Field>
        <Field label="Company"><Input value={value.company} onChange={(e) => onChange({ ...value, company: e.target.value })} /></Field>
        <Field label="Phone" error={errors.phone}><Input value={value.phone} onChange={(e) => onChange({ ...value, phone: e.target.value })} /></Field>
        <Field label="Email" error={errors.email}><Input type="email" value={value.email} onChange={(e) => onChange({ ...value, email: e.target.value })} /></Field>
        <Field label="Address line 1" required className="sm:col-span-2" error={errors.line1}><Input value={a.line1} onChange={(e) => setA("line1", e.target.value)} /></Field>
        <Field label="Address line 2" className="sm:col-span-2"><Input value={a.line2} onChange={(e) => setA("line2", e.target.value)} /></Field>
        <Field label="City" required error={errors.city}><Input value={a.city} onChange={(e) => setA("city", e.target.value)} /></Field>
        <Field label="State / region"><Input value={a.state} onChange={(e) => setA("state", e.target.value)} /></Field>
        <Field label="Postal code"><Input value={a.postal_code} onChange={(e) => setA("postal_code", e.target.value)} /></Field>
        <Field label="Country" required error={errors.country_code}><CountrySelect aria-label={`${title} country`} value={a.country_code} onChange={(v) => setA("country_code", v)} /></Field>
      </div>
    </fieldset>
  );
}

/** Convert UI party to API payload (empty strings -> null). */
export function partyPayload(p: PartyValue) {
  const n = (s: string) => (s.trim() ? s.trim() : null);
  return { name: p.name.trim(), company: n(p.company), email: n(p.email), phone: n(p.phone),
    address: { line1: p.address.line1.trim(), line2: n(p.address.line2), city: p.address.city.trim(), state: n(p.address.state), postal_code: n(p.address.postal_code), country_code: p.address.country_code } };
}

export function UserSelect({ permission, value, onChange, label = "Assigned to", allowEmpty = true }: { permission: string; value: string; onChange: (v: string) => void; label?: string; allowEmpty?: boolean }) {
  const [users, setUsers] = useState<{ id: string; full_name: string }[]>([]);
  useEffect(() => { api<{ id: string; full_name: string }[]>(`/users/assignable?permission=${permission}`).then(setUsers).catch(() => setUsers([])); }, [permission]);
  return (
    <Select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      {allowEmpty && <option value="">Unassigned</option>}
      {users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
    </Select>
  );
}

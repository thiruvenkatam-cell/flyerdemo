"use client";

import { Plus, Trash2 } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { Alert, Badge, Button, Card, Checkbox, Dialog, EmptyState, Field, Input, PageHeader, Select, Spinner, Tabs, Textarea, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { date, dateTime, humanize } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useReference } from "@/lib/reference";

type FieldDef = { name: string; label: string; type: "text" | "number" | "bool" | "select" | "textarea"; options?: string[]; nullable?: boolean };
const KINDS: Record<string, { label: string; refKey: string; fields: FieldDef[] }> = {
  services: { label: "Services", refKey: "services", fields: [{ name: "code", label: "Code", type: "text" }, { name: "name", label: "Name", type: "text" }, { name: "volumetric_divisor", label: "Volumetric divisor (cm³/kg)", type: "number" },
    { name: "min_chargeable_weight_kg", label: "Minimum chargeable kg", type: "text" }, { name: "weight_rounding_increment_kg", label: "Rounding increment kg", type: "text" },
    { name: "default_transit_days_min", label: "Transit days min", type: "number", nullable: true }, { name: "default_transit_days_max", label: "Transit days max", type: "number", nullable: true },
    { name: "description", label: "Description", type: "textarea", nullable: true }, { name: "is_active", label: "Active", type: "bool" }] },
  "shipping-terms": { label: "Shipping terms", refKey: "shipping_terms", fields: [{ name: "code", label: "Code", type: "text" }, { name: "name", label: "Name", type: "text" },
    { name: "duties_payer", label: "Duties payer", type: "select", options: ["shipper", "consignee", "third_party"] }, { name: "taxes_payer", label: "Taxes payer", type: "select", options: ["shipper", "consignee", "third_party"] },
    { name: "customer_wording", label: "Customer-facing wording (requires company approval)", type: "textarea" }, { name: "is_active", label: "Active", type: "bool" }] },
  statuses: { label: "Shipment statuses", refKey: "statuses", fields: [{ name: "code", label: "Code", type: "text" }, { name: "label", label: "Staff label", type: "text" }, { name: "customer_label", label: "Customer label", type: "text" },
    { name: "category", label: "Category", type: "select", options: ["pre_transit", "in_transit", "customs", "delivery", "terminal", "exception"] }, { name: "sort_order", label: "Order", type: "number" },
    { name: "notify_event", label: "Notification event", type: "text", nullable: true }, { name: "is_terminal", label: "Final status", type: "bool" }, { name: "is_exception", label: "Exception", type: "bool" },
    { name: "customer_visible", label: "Visible to customers", type: "bool" }, { name: "is_active", label: "Active", type: "bool" }] },
  "document-types": { label: "Document types", refKey: "document_types", fields: [{ name: "code", label: "Code", type: "text" }, { name: "name", label: "Name", type: "text" },
    { name: "retention_days", label: "Retention (days)", type: "number", nullable: true }, { name: "is_sensitive", label: "Sensitive (restricted access)", type: "bool" },
    { name: "customer_uploadable", label: "Customers may upload", type: "bool" }, { name: "customer_visible", label: "Visible to customers by default", type: "bool" }, { name: "is_active", label: "Active", type: "bool" }] },
  countries: { label: "Countries", refKey: "countries", fields: [{ name: "code", label: "ISO code", type: "text" }, { name: "name", label: "Name", type: "text" }, { name: "is_origin", label: "Origin", type: "bool" },
    { name: "is_destination", label: "Destination served", type: "bool" }, { name: "is_active", label: "Active", type: "bool" }] },
  currencies: { label: "Currencies", refKey: "currencies", fields: [{ name: "code", label: "ISO code", type: "text" }, { name: "name", label: "Name", type: "text" }, { name: "is_active", label: "Active", type: "bool" }] },
  "claim-policies": { label: "Claim policies", refKey: "claim_policies", fields: [{ name: "code", label: "Code", type: "text" }, { name: "name", label: "Name", type: "text" }, { name: "currency", label: "Currency", type: "text" },
    { name: "max_liability_per_kg", label: "Max liability per kg", type: "text", nullable: true }, { name: "max_liability_per_shipment", label: "Max liability per shipment", type: "text", nullable: true },
    { name: "damage_filing_deadline_days", label: "Damage filing deadline (days)", type: "number", nullable: true }, { name: "loss_filing_deadline_days", label: "Loss filing deadline (days)", type: "number", nullable: true },
    { name: "terms", label: "Policy terms (approved wording)", type: "textarea", nullable: true }, { name: "is_default", label: "Default policy", type: "bool" }, { name: "is_active", label: "Active", type: "bool" }] },
  "tax-rates": { label: "Tax rates", refKey: "tax_rates", fields: [{ name: "code", label: "Code", type: "text" }, { name: "name", label: "Name", type: "text" }, { name: "rate_percent", label: "Rate %", type: "text" }, { name: "is_active", label: "Active", type: "bool" }] },
};

function Settings() {
  const { can } = useStaff();
  const sp = useSearchParams();
  const [tab, setTab] = useState(sp.get("tab") || (can("settings.view") ? "business" : "rates"));
  return (
    <>
      <PageHeader title="System Settings" crumbs={[{ label: "Administration" }, { label: "Settings" }]} subtitle="Business rules are configuration, not code. Every change is recorded in the audit log with before/after values." />
      <Tabs value={tab} onChange={setTab} tabs={[
        { id: "business", label: "Business rules", hidden: !can("settings.view") }, { id: "rates", label: "Rate cards & surcharges", hidden: !can("ratecards.view") },
        { id: "reference", label: "Reference data", hidden: !can("settings.view") }, { id: "customs", label: "Customs checklists", hidden: !can("settings.view") },
        { id: "integrations", label: "Integrations & health", hidden: !can("settings.view") },
      ]} />
      {tab === "business" && <Business />}
      {tab === "rates" && <Rates />}
      {tab === "reference" && <Reference />}
      {tab === "customs" && <CustomsReqs />}
      {tab === "integrations" && <Integrations />}
    </>
  );
}

function Business() {
  const { can } = useStaff();
  const toast = useToast();
  const { data, reload } = useApi<{ key: string; value: unknown; default: unknown; description: string; type: string; updated_at: string | null }[]>("/settings");
  const [vals, setVals] = useState<Record<string, string>>({});
  if (!data) return <Spinner />;
  const save = async (k: string, type: string) => {
    const raw = vals[k];
    const value = type === "int" ? Number(raw) : type === "bool" ? raw === "true" : type === "list" ? raw.split(",").map((x) => x.trim()).filter(Boolean) : raw;
    try { await api(`/settings/${k}`, { method: "PUT", body: { value } }); toast("success", "Saved"); setVals((v) => { const n = { ...v }; delete n[k]; return n; }); reload(); } catch (e) { toast("danger", apiErrors(e).general); }
  };
  return (
    <Card bodyClassName="p-0"><ul className="divide-y divide-border">{data.map((s) => {
      const cur = vals[s.key] ?? (Array.isArray(s.value) ? (s.value as string[]).join(", ") : String(s.value));
      return (
        <li key={s.key} className="grid gap-2 px-4 py-3 md:grid-cols-[1fr_320px_auto] md:items-center">
          <div><p className="text-sm font-medium">{s.description}</p><p className="text-xs text-muted"><code>{s.key}</code>{s.updated_at ? ` · changed ${dateTime(s.updated_at)}` : " · default"}</p></div>
          {s.type === "bool" ? <Select aria-label={s.key} disabled={!can("settings.manage")} value={cur} onChange={(e) => setVals({ ...vals, [s.key]: e.target.value })}><option value="true">Yes</option><option value="false">No</option></Select>
            : s.key === "credit_policy" ? <Select aria-label={s.key} disabled={!can("settings.manage")} value={cur} onChange={(e) => setVals({ ...vals, [s.key]: e.target.value })}><option value="none">No checks</option><option value="warn">Warn only</option><option value="block">Block confirmation</option></Select>
            : s.key === "booking_terms_text" || s.key === "company_address" ? <Textarea aria-label={s.key} disabled={!can("settings.manage")} value={cur} onChange={(e) => setVals({ ...vals, [s.key]: e.target.value })} />
            : <Input aria-label={s.key} disabled={!can("settings.manage")} value={cur} onChange={(e) => setVals({ ...vals, [s.key]: e.target.value })} />}
          {can("settings.manage") && <Button size="sm" variant="secondary" disabled={vals[s.key] === undefined} onClick={() => save(s.key, s.type)}>Save</Button>}
        </li>
      );
    })}</ul></Card>
  );
}

function Reference() {
  const { ref, reload } = useReference();
  const { can } = useStaff();
  const toast = useToast();
  const [kind, setKind] = useState("services");
  const [edit, setEdit] = useState<Record<string, unknown> | null>(null);
  const [err, setErr] = useState<string | null>(null);
  if (!ref) return <Spinner />;
  const def = KINDS[kind];
  const rows = (ref as unknown as Record<string, Record<string, unknown>[]>)[def.refKey] || [];
  const save = async () => {
    setErr(null);
    const body: Record<string, unknown> = {};
    for (const f of def.fields) {
      const x = edit![f.name];
      body[f.name] = f.type === "number" ? (x === "" || x === null || x === undefined ? null : Number(x)) : f.type === "bool" ? !!x : (x === "" && f.nullable ? null : x ?? "");
    }
    try { await api(`/config/${kind}`, { method: "PUT", body }); toast("success", "Saved"); setEdit(null); reload(); } catch (e) { setErr(apiErrors(e).general); }
  };
  return (
    <>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Select aria-label="Reference table" value={kind} onChange={(e) => setKind(e.target.value)} className="w-60">{Object.entries(KINDS).map(([k, d]) => <option key={k} value={k}>{d.label}</option>)}</Select>
        {can("settings.manage") && <Button size="sm" onClick={() => { setErr(null); setEdit(Object.fromEntries(def.fields.map((f) => [f.name, f.type === "bool" ? f.name === "is_active" : ""]))); }}><Plus className="h-4 w-4" /> Add</Button>}
      </div>
      <Card bodyClassName="p-0"><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="bg-surface-2 text-left text-xs text-muted">{def.fields.slice(0, 6).map((f) => <th key={f.name} className="px-3 py-2">{f.label}</th>)}<th /></tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i} className="border-t border-border">{def.fields.slice(0, 6).map((f) => <td key={f.name} className="px-3 py-2">{f.type === "bool" ? (r[f.name] ? "Yes" : "No") : String(r[f.name] ?? "—")}</td>)}
          <td className="px-3 py-2 text-right">{can("settings.manage") && <Button size="sm" variant="ghost" onClick={() => { setErr(null); setEdit({ ...r }); }}>Edit</Button>}</td></tr>)}</tbody></table></div></Card>
      <Dialog open={!!edit} onClose={() => setEdit(null)} title={`${def.label}`} wide footer={<><Button variant="secondary" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save}>Save</Button></>}>
        {edit && <div className="grid gap-3 sm:grid-cols-2">
          {err && <div className="sm:col-span-2"><Alert tone="danger">{err}</Alert></div>}
          {def.fields.map((f) => f.type === "bool" ? <Checkbox key={f.name} label={f.label} checked={!!edit[f.name]} onChange={(e) => setEdit({ ...edit, [f.name]: e.target.checked })} />
            : f.type === "select" ? <Field key={f.name} label={f.label}><Select value={String(edit[f.name] ?? "")} onChange={(e) => setEdit({ ...edit, [f.name]: e.target.value })}><option value="">—</option>{f.options!.map((o) => <option key={o} value={o}>{humanize(o)}</option>)}</Select></Field>
            : f.type === "textarea" ? <Field key={f.name} label={f.label} className="sm:col-span-2"><Textarea value={String(edit[f.name] ?? "")} onChange={(e) => setEdit({ ...edit, [f.name]: e.target.value })} /></Field>
            : <Field key={f.name} label={f.label}><Input value={String(edit[f.name] ?? "")} onChange={(e) => setEdit({ ...edit, [f.name]: e.target.value })} /></Field>)}
          <p className="text-xs text-muted sm:col-span-2">Records are matched by code; saving an existing code updates it.</p>
        </div>}
      </Dialog>
    </>
  );
}

type Rule = { origin_country: string; destination_country: string; weight_from_kg: string; weight_to_kg: string; rate_type: string; amount: string; cost_amount?: string | null; transit_days_min: number | null; transit_days_max: number | null };
type RC = { id: string; name: string; customer_id: string | null; service_id: string; currency: string; valid_from: string; valid_to: string | null; min_chargeable_weight_kg: string | null; volumetric_divisor_override: number | null; is_active: boolean; notes: string | null; rules: Rule[] };
type Sur = { id: string; code: string; name: string; calc_type: string; amount: string; currency: string | null; service_id: string | null; destination_country: string | null; remote_postal_prefixes: string[] | null; automatic: boolean; taxable: boolean; is_active: boolean; valid_from: string | null; valid_to: string | null };

function Rates() {
  const { can } = useStaff();
  const { ref } = useReference();
  const toast = useToast();
  const { data: cards, reload } = useApi<RC[]>("/rate-cards");
  const { data: surs, reload: reloadS } = useApi<Sur[]>("/surcharges");
  const [edit, setEdit] = useState<RC | null>(null);
  const [sur, setSur] = useState<Partial<Sur> | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const manage = can("ratecards.manage");
  const margin = can("quotations.view_margin");
  if (!cards || !surs) return <Spinner />;
  const saveCard = async () => {
    setErr(null);
    const n = (x: unknown) => (x === "" || x === undefined ? null : x);
    const body = { name: edit!.name, customer_id: n(edit!.customer_id), service_id: edit!.service_id, currency: edit!.currency, valid_from: edit!.valid_from, valid_to: n(edit!.valid_to),
      min_chargeable_weight_kg: n(edit!.min_chargeable_weight_kg), volumetric_divisor_override: n(edit!.volumetric_divisor_override), is_active: edit!.is_active, notes: n(edit!.notes),
      rules: edit!.rules.map((r) => ({ ...r, cost_amount: n(r.cost_amount), transit_days_min: n(r.transit_days_min), transit_days_max: n(r.transit_days_max) })) };
    try { if (edit!.id) await api(`/rate-cards/${edit!.id}`, { method: "PUT", body }); else await api("/rate-cards", { body }); toast("success", "Rate card saved (change audited)"); setEdit(null); reload(); }
    catch (e) { setErr(apiErrors(e).general); }
  };
  const setRule = (i: number, k: keyof Rule, v: string) => setEdit({ ...edit!, rules: edit!.rules.map((r, j) => (j === i ? { ...r, [k]: v } : r)) });
  return (
    <div className="grid gap-4">
      <Alert tone="info">Rates here are the company's own tariffs. Quotes never claim to be confirmed carrier prices.</Alert>
      <Card title="Rate cards" bodyClassName="p-0" actions={manage && <Button size="sm" onClick={() => { setErr(null); setEdit({ id: "", name: "", customer_id: null, service_id: ref?.services[0]?.id ?? "", currency: "INR", valid_from: new Date().toISOString().slice(0, 10), valid_to: null, min_chargeable_weight_kg: null, volumetric_divisor_override: null, is_active: true, notes: null, rules: [] }); }}><Plus className="h-4 w-4" /> New rate card</Button>}>
        {cards.length === 0 ? <EmptyState title="No rate cards">Quotations need a rate card for the lane, or a manual base charge.</EmptyState> : (
          <ul className="divide-y divide-border">{cards.map((c) => <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
            <div><b>{c.name}</b> {c.customer_id ? <Badge tone="info">Customer-specific</Badge> : <Badge>Standard</Badge>} {!c.is_active && <Badge tone="danger">Inactive</Badge>}
              <div className="text-xs text-muted">{ref?.services.find((s) => s.id === c.service_id)?.name} · {c.currency} · from {date(c.valid_from)}{c.valid_to ? ` to ${date(c.valid_to)}` : ""} · {c.rules.length} slabs</div></div>
            <Button size="sm" variant="ghost" onClick={() => { setErr(null); setEdit(JSON.parse(JSON.stringify(c))); }}>{manage ? "Edit" : "View"}</Button></li>)}</ul>
        )}
      </Card>
      <Card title="Surcharges" bodyClassName="p-0" actions={manage && <Button size="sm" onClick={() => { setErr(null); setSur({ code: "", name: "", calc_type: "percent_of_base", amount: "", automatic: true, taxable: true, is_active: true }); }}><Plus className="h-4 w-4" /> New surcharge</Button>}>
        {surs.length === 0 ? <EmptyState title="No surcharges" /> : <table className="w-full text-sm"><tbody>{surs.map((s) => <tr key={s.id} className="border-t border-border first:border-0">
          <td className="px-3 py-2"><b>{s.code}</b> <span className="text-muted">{s.name}</span></td><td className="px-3 py-2">{s.calc_type === "percent_of_base" ? `${s.amount}% of base` : `${s.amount} ${s.currency ?? ""} ${s.calc_type === "per_kg" ? "/kg" : "fixed"}`}</td>
          <td className="px-3 py-2 text-xs text-muted">{s.destination_country ?? "all destinations"}{s.remote_postal_prefixes?.length ? ` · postcodes ${s.remote_postal_prefixes.join(",")}*` : ""}</td>
          <td className="px-3 py-2">{s.is_active ? <Badge tone="success">Active</Badge> : <Badge>Off</Badge>}</td><td className="px-3 py-2 text-right">{manage && <Button size="sm" variant="ghost" onClick={() => setSur({ ...s })}>Edit</Button>}</td></tr>)}</tbody></table>}
      </Card>
      <Dialog open={!!edit} onClose={() => setEdit(null)} title={edit?.id ? `Rate card: ${edit.name}` : "New rate card"} wide footer={manage && <><Button variant="secondary" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={saveCard}>Save</Button></>}>
        {edit && <div className="grid gap-3">
          {err && <Alert tone="danger">{err}</Alert>}
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Name"><Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label="Service"><Select value={edit.service_id} onChange={(e) => setEdit({ ...edit, service_id: e.target.value })}>{ref?.services.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
            <Field label="Currency"><Input value={edit.currency} maxLength={3} onChange={(e) => setEdit({ ...edit, currency: e.target.value.toUpperCase() })} /></Field>
            <Field label="Valid from"><Input type="date" value={edit.valid_from} onChange={(e) => setEdit({ ...edit, valid_from: e.target.value })} /></Field>
            <Field label="Valid to"><Input type="date" value={edit.valid_to ?? ""} onChange={(e) => setEdit({ ...edit, valid_to: e.target.value || null })} /></Field>
            <Field label="Divisor override" hint="Blank = service divisor"><Input inputMode="numeric" value={edit.volumetric_divisor_override ?? ""} onChange={(e) => setEdit({ ...edit, volumetric_divisor_override: e.target.value ? Number(e.target.value) : null })} /></Field>
            <Field label="Customer ID (blank = standard tariff)" className="sm:col-span-2"><Input value={edit.customer_id ?? ""} onChange={(e) => setEdit({ ...edit, customer_id: e.target.value || null })} /></Field>
            <div className="flex items-end"><Checkbox label="Active" checked={edit.is_active} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} /></div>
          </div>
          <p className="text-sm font-medium">Weight slabs (from &lt; chargeable ≤ to)</p>
          <div className="overflow-x-auto"><table className="text-xs"><thead><tr className="text-left text-muted"><th>Origin</th><th>Dest.</th><th>From kg</th><th>To kg</th><th>Type</th><th>Rate</th>{margin && <th>Cost</th>}<th>Days</th><th /></tr></thead>
            <tbody>{edit.rules.map((r, i) => <tr key={i}>
              <td><Input className="h-8 w-14" value={r.origin_country} maxLength={2} onChange={(e) => setRule(i, "origin_country", e.target.value.toUpperCase())} /></td>
              <td><Input className="h-8 w-14" value={r.destination_country} maxLength={2} onChange={(e) => setRule(i, "destination_country", e.target.value.toUpperCase())} /></td>
              <td><Input className="h-8 w-20" value={r.weight_from_kg} onChange={(e) => setRule(i, "weight_from_kg", e.target.value)} /></td>
              <td><Input className="h-8 w-20" value={r.weight_to_kg} onChange={(e) => setRule(i, "weight_to_kg", e.target.value)} /></td>
              <td><Select className="h-8 w-24" value={r.rate_type} onChange={(e) => setRule(i, "rate_type", e.target.value)}><option value="per_kg">per kg</option><option value="flat">flat</option></Select></td>
              <td><Input className="h-8 w-24" value={r.amount} onChange={(e) => setRule(i, "amount", e.target.value)} /></td>
              {margin && <td><Input className="h-8 w-24" value={r.cost_amount ?? ""} onChange={(e) => setRule(i, "cost_amount", e.target.value)} /></td>}
              <td><div className="flex gap-1"><Input className="h-8 w-12" value={r.transit_days_min ?? ""} onChange={(e) => setRule(i, "transit_days_min", e.target.value)} /><Input className="h-8 w-12" value={r.transit_days_max ?? ""} onChange={(e) => setRule(i, "transit_days_max", e.target.value)} /></div></td>
              <td><Button size="sm" variant="ghost" aria-label="Remove slab" onClick={() => setEdit({ ...edit, rules: edit.rules.filter((_, j) => j !== i) })}><Trash2 className="h-4 w-4" /></Button></td></tr>)}</tbody></table></div>
          {manage && <Button size="sm" variant="secondary" onClick={() => setEdit({ ...edit, rules: [...edit.rules, { origin_country: "IN", destination_country: "", weight_from_kg: "0", weight_to_kg: "", rate_type: "per_kg", amount: "", cost_amount: null, transit_days_min: null, transit_days_max: null }] })}><Plus className="h-4 w-4" /> Add slab</Button>}
        </div>}
      </Dialog>
      <Dialog open={!!sur} onClose={() => setSur(null)} title="Surcharge" footer={<><Button variant="secondary" onClick={() => setSur(null)}>Cancel</Button><Button onClick={async () => {
        setErr(null);
        const body = { code: sur!.code, name: sur!.name, calc_type: sur!.calc_type, amount: sur!.amount, currency: sur!.currency || null, service_id: sur!.service_id || null, destination_country: sur!.destination_country || null,
          remote_postal_prefixes: sur!.remote_postal_prefixes?.length ? sur!.remote_postal_prefixes : null, automatic: sur!.automatic, taxable: sur!.taxable, is_active: sur!.is_active, valid_from: sur!.valid_from || null, valid_to: sur!.valid_to || null };
        try { if (sur!.id) await api(`/surcharges/${sur!.id}`, { method: "PUT", body }); else await api("/surcharges", { body }); toast("success", "Saved"); setSur(null); reloadS(); } catch (e) { setErr(apiErrors(e).general); }
      }}>Save</Button></>}>
        {sur && <div className="grid gap-3 sm:grid-cols-2">
          {err && <div className="sm:col-span-2"><Alert tone="danger">{err}</Alert></div>}
          <Field label="Code"><Input value={sur.code} onChange={(e) => setSur({ ...sur, code: e.target.value.toUpperCase() })} /></Field>
          <Field label="Name"><Input value={sur.name} onChange={(e) => setSur({ ...sur, name: e.target.value })} /></Field>
          <Field label="Calculation"><Select value={sur.calc_type} onChange={(e) => setSur({ ...sur, calc_type: e.target.value })}><option value="percent_of_base">% of base freight</option><option value="fixed">Fixed amount</option><option value="per_kg">Per chargeable kg</option></Select></Field>
          <Field label="Amount / %"><Input value={sur.amount} onChange={(e) => setSur({ ...sur, amount: e.target.value })} /></Field>
          <Field label="Currency (fixed/per kg)"><Input value={sur.currency ?? ""} maxLength={3} onChange={(e) => setSur({ ...sur, currency: e.target.value.toUpperCase() })} /></Field>
          <Field label="Destination country (blank = all)"><Input value={sur.destination_country ?? ""} maxLength={2} onChange={(e) => setSur({ ...sur, destination_country: e.target.value.toUpperCase() })} /></Field>
          <Field label="Remote postcode prefixes" hint="Comma separated; blank = all postcodes" className="sm:col-span-2"><Input value={(sur.remote_postal_prefixes || []).join(",")} onChange={(e) => setSur({ ...sur, remote_postal_prefixes: e.target.value.split(",").map((x) => x.trim()).filter(Boolean) })} /></Field>
          <Checkbox label="Apply automatically" checked={!!sur.automatic} onChange={(e) => setSur({ ...sur, automatic: e.target.checked })} />
          <Checkbox label="Taxable" checked={!!sur.taxable} onChange={(e) => setSur({ ...sur, taxable: e.target.checked })} />
          <Checkbox label="Active" checked={!!sur.is_active} onChange={(e) => setSur({ ...sur, is_active: e.target.checked })} />
        </div>}
      </Dialog>
    </div>
  );
}

function CustomsReqs() {
  const { can } = useStaff();
  const { ref } = useReference();
  const toast = useToast();
  const { data, reload } = useApi<{ id: string; destination_country: string | null; document_type_code: string; is_mandatory: boolean; min_declared_value: string | null; notes: string | null; is_active: boolean }[]>("/config/customs-requirements");
  const [v, setV] = useState({ destination_country: "", document_type_code: "commercial_invoice", is_mandatory: true, min_declared_value: "", notes: "" });
  if (!data) return <Spinner />;
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card title="Destination requirements" className="lg:col-span-2" bodyClassName="p-0">
        {data.length === 0 ? <EmptyState title="None configured" /> : <table className="w-full text-sm"><tbody>{data.map((r) => <tr key={r.id} className="border-t border-border first:border-0">
          <td className="px-3 py-2">{r.destination_country ?? "All"}</td><td className="px-3 py-2">{ref?.document_types.find((d) => d.code === r.document_type_code)?.name}</td>
          <td className="px-3 py-2">{r.is_mandatory ? "Mandatory" : "If applicable"}</td><td className="px-3 py-2 text-xs text-muted">{r.min_declared_value ? `≥ ${r.min_declared_value} declared · ` : ""}{r.notes}</td>
          <td className="px-3 py-2">{can("settings.manage") && <Button size="sm" variant="ghost" onClick={async () => { await api(`/config/customs-requirements/${r.id}`, { method: "PUT", body: { ...r, is_active: !r.is_active } }); reload(); }}>{r.is_active ? "Disable" : "Enable"}</Button>}</td></tr>)}</tbody></table>}
      </Card>
      {can("settings.manage") && <Card title="Add requirement"><div className="grid gap-3">
        <Field label="Destination (ISO, blank = all)"><Input maxLength={2} value={v.destination_country} onChange={(e) => setV({ ...v, destination_country: e.target.value.toUpperCase() })} /></Field>
        <Field label="Document"><Select value={v.document_type_code} onChange={(e) => setV({ ...v, document_type_code: e.target.value })}>{ref?.document_types.map((d) => <option key={d.code} value={d.code}>{d.name}</option>)}</Select></Field>
        <Field label="Only when declared value ≥"><Input inputMode="decimal" value={v.min_declared_value} onChange={(e) => setV({ ...v, min_declared_value: e.target.value })} /></Field>
        <Field label="Notes"><Input value={v.notes} onChange={(e) => setV({ ...v, notes: e.target.value })} /></Field>
        <Checkbox label="Mandatory" checked={v.is_mandatory} onChange={(e) => setV({ ...v, is_mandatory: e.target.checked })} />
        <Button onClick={async () => { try { await api("/config/customs-requirements", { body: { ...v, destination_country: v.destination_country || null, min_declared_value: v.min_declared_value || null, notes: v.notes || null } }); toast("success", "Added"); reload(); } catch (e) { toast("danger", apiErrors(e).general); } }}>Add</Button>
      </div></Card>}
    </div>
  );
}

type Health = { storage: { backend: string; ok: boolean; detail: string }; email: { provider: string; note: string | null; has_failed_messages: boolean }; sms: { provider: string; status: string };
  ai_assistant: { enabled: boolean; provider: string; external_customer_data: boolean }; rate_limit_store: string;
  carriers: { code: string; name: string; adapter: string; sync_enabled: boolean; configured: boolean; last_sync_success_at: string | null; last_sync_error: string | null; consecutive_failures: number }[] };

function Integrations() {
  const { data } = useApi<Health>("/integrations/health");
  if (!data) return <Spinner />;
  const ok = (b: boolean, t: string) => <Badge tone={b ? "success" : "warning"}>{t}</Badge>;
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card title="Document storage">{ok(data.storage.ok, data.storage.ok ? "Reachable" : "Problem")} <span className="text-sm">{data.storage.backend} — {data.storage.detail}</span>
        {data.storage.backend === "local" && <p className="mt-2 text-xs text-warning">Local storage is for development. Use private S3-compatible storage (e.g. Cloudflare R2) in production.</p>}</Card>
      <Card title="Email">{ok(data.email.provider === "smtp", data.email.provider)} {data.email.note && <p className="mt-2 text-xs text-warning">{data.email.note}</p>}{data.email.has_failed_messages && <p className="mt-1 text-xs text-danger">Some messages failed — see Notifications.</p>}</Card>
      <Card title="SMS / WhatsApp"><Badge>{data.sms.provider}</Badge> <span className="text-sm text-muted">{data.sms.status}</span></Card>
      <Card title="AI assistant"><Badge tone={data.ai_assistant.enabled ? "info" : "neutral"}>{data.ai_assistant.enabled ? "Enabled" : "Disabled"}</Badge> <span className="text-sm">provider: {data.ai_assistant.provider}</span>
        <p className="mt-1 text-xs text-muted">Customer data sent externally: {data.ai_assistant.external_customer_data ? "allowed" : "no"}</p></Card>
      <Card title="Rate limiting"><span className="text-sm">{data.rate_limit_store}</span></Card>
      <Card title="Carrier integrations" className="md:col-span-2" bodyClassName="p-0"><table className="w-full text-sm"><tbody>{data.carriers.map((c) => <tr key={c.code} className="border-t border-border first:border-0">
        <td className="px-3 py-2">{c.name}</td><td className="px-3 py-2">{c.adapter === "manual" ? <Badge>Manual</Badge> : ok(c.configured, c.configured ? "Configured" : "Unconfigured")}</td>
        <td className="px-3 py-2 text-xs">{c.sync_enabled ? `Last success ${dateTime(c.last_sync_success_at)}` : "Sync off"}</td><td className="px-3 py-2 text-xs text-danger">{c.last_sync_error}</td></tr>)}</tbody></table></Card>
    </div>
  );
}

export default function Page() { return <Suspense><Settings /></Suspense>; }

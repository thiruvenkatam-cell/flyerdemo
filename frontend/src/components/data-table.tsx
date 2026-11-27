"use client";

import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import React, { useState } from "react";
import { Page, qs } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useApi, useDebounced } from "@/lib/hooks";
import { EmptyState, ErrorBox, Input, Select, Spinner } from "./ui";

export type Column<T> = { key: string; header: string; render: (row: T) => React.ReactNode; sort?: string; className?: string; mobileHidden?: boolean };
export type FilterDef = { name: string; label: string; options: { value: string; label: string }[] };

/**
 * Server-side paginated, searchable, sortable table. Rows link to detail pages when rowHref is given.
 * On small screens columns marked mobileHidden collapse so the table stays readable.
 */
export function DataTable<T extends { id?: string | number }>({
  endpoint, columns, rowHref, filters = [], searchPlaceholder = "Search…", extraParams = {}, emptyTitle = "Nothing here yet", emptyText, search = true, defaultSort, reloadKey,
}: {
  endpoint: string; columns: Column<T>[]; rowHref?: (row: T) => string; filters?: FilterDef[]; searchPlaceholder?: string;
  extraParams?: Record<string, string | number | boolean | undefined>; emptyTitle?: string; emptyText?: string; search?: boolean; defaultSort?: string; reloadKey?: unknown;
}) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<string | undefined>(defaultSort);
  const [filterVals, setFilterVals] = useState<Record<string, string>>({});
  const dq = useDebounced(q);
  const url = `${endpoint}${qs({ q: search ? dq : undefined, page, page_size: 25, sort, ...filterVals, ...extraParams })}`;
  const { data, error, loading } = useApi<Page<T>>(url, [reloadKey]);
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div className="animate-in overflow-hidden rounded-2xl border border-border bg-surface shadow-card">
      {(search || filters.length > 0) && (
        <div className="flex flex-col gap-2 border-b border-border bg-surface-2/60 p-3 sm:flex-row sm:items-center">
          {search && (
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted" aria-hidden />
              <Input aria-label="Search" placeholder={searchPlaceholder} value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} className="rounded-full pl-9" />
            </div>
          )}
          {filters.map((f) => (
            <Select key={f.name} aria-label={f.label} value={filterVals[f.name] || ""} className="rounded-full sm:w-52"
              onChange={(e) => { setFilterVals((v) => ({ ...v, [f.name]: e.target.value })); setPage(1); }}>
              <option value="">{f.label}: all</option>
              {f.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </Select>
          ))}
        </div>
      )}
      {error ? <div className="p-3"><ErrorBox error={error} /></div> : loading && !data ? <Spinner /> : data && data.items.length === 0 ? (
        <EmptyState title={emptyTitle}>{emptyText ?? "Try a different search or filter."}</EmptyState>
      ) : data ? (
        <div className={cn("overflow-x-auto", loading && "opacity-60")}>
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-[11px] uppercase tracking-wide text-muted">
                {columns.map((c) => (
                  <th key={c.key} scope="col" className={cn("px-4 py-3 font-semibold", c.mobileHidden && "hidden md:table-cell", c.className)}
                    aria-sort={c.sort && sort?.replace("-", "") === c.sort ? (sort.startsWith("-") ? "descending" : "ascending") : undefined}>
                    {c.sort ? (
                      <button className="inline-flex items-center gap-1 uppercase hover:text-brand" onClick={() => setSort(sort === c.sort ? `-${c.sort}` : c.sort)}>
                        {c.header}
                        {sort === c.sort ? <ArrowUp className="h-3 w-3" /> : sort === `-${c.sort}` ? <ArrowDown className="h-3 w-3" /> : null}
                      </button>
                    ) : c.header}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.items.map((row, i) => (
                <tr key={String(row.id ?? i)} tabIndex={rowHref ? 0 : undefined}
                  onClick={rowHref ? () => router.push(rowHref(row)) : undefined}
                  onKeyDown={rowHref ? (e) => { if (e.key === "Enter") router.push(rowHref(row)); } : undefined}
                  className={cn("border-b border-border/70 transition-colors last:border-0 even:bg-surface-2/40", rowHref && "cursor-pointer hover:bg-brand-50 focus:bg-brand-50")}>
                  {columns.map((c) => (
                    <td key={c.key} className={cn("px-4 py-3 align-middle", c.mobileHidden && "hidden md:table-cell", c.className)}>{c.render(row)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {data && data.total > 0 && (
        <div className="flex items-center justify-between border-t border-border bg-surface-2/60 px-4 py-2.5 text-xs text-muted">
          <span className="tabular">{(page - 1) * data.page_size + 1}–{Math.min(page * data.page_size, data.total)} of {data.total}</span>
          <div className="flex items-center gap-1.5">
            <button aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)} className="rounded-lg border border-border bg-surface p-1.5 hover:bg-brand-50 disabled:opacity-40"><ChevronLeft className="h-4 w-4" /></button>
            <span className="tabular px-2">Page {page} of {pages}</span>
            <button aria-label="Next page" disabled={page >= pages} onClick={() => setPage(page + 1)} className="rounded-lg border border-border bg-surface p-1.5 hover:bg-brand-50 disabled:opacity-40"><ChevronRight className="h-4 w-4" /></button>
          </div>
        </div>
      )}
    </div>
  );
}

"use client";

import { usePathname, useRouter } from "next/navigation";
import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";

export type StaffUser = { id: string; email: string; full_name: string; avatar_url: string | null; roles: string[]; permissions: string[]; must_change_password: boolean };
export type PortalAccount = { customer_id: string; code: string; name: string; role: string; can_view_invoices: boolean; can_book: boolean };
export type PortalUser = { id: string; email: string; full_name: string; avatar_url: string | null; phone: string | null; email_notifications: boolean; accounts: PortalAccount[] };

type Ctx<U> = { user: U | null; loading: boolean; reload: () => Promise<void>; logout: () => Promise<void> };

const StaffCtx = createContext<Ctx<StaffUser> & { can: (p: string) => boolean }>({ user: null, loading: true, reload: async () => {}, logout: async () => {}, can: () => false });
const PortalCtx = createContext<Ctx<PortalUser>>({ user: null, loading: true, reload: async () => {}, logout: async () => {} });

export function StaffAuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<StaffUser | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();
  const path = usePathname();
  const reload = useCallback(async () => {
    try {
      setUser(await api<StaffUser>("/auth/me"));
    } catch {
      setUser(null);
      router.replace(`/login?next=${encodeURIComponent(path)}`);
    } finally {
      setLoading(false);
    }
  }, [router, path]);
  useEffect(() => { reload(); /* once on mount */ // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const logout = useCallback(async () => {
    try { await api("/auth/logout", { method: "POST" }); } catch { /* already signed out */ }
    setUser(null);
    router.replace("/login");
  }, [router]);
  const can = useCallback((p: string) => !!user?.permissions.includes(p), [user]);
  return <StaffCtx.Provider value={{ user, loading, reload, logout, can }}>{children}</StaffCtx.Provider>;
}

export function PortalAuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<PortalUser | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();
  const reload = useCallback(async () => {
    try {
      setUser(await api<PortalUser>("/portal/auth/me"));
    } catch {
      setUser(null);
      router.replace("/portal/login");
    } finally {
      setLoading(false);
    }
  }, [router]);
  useEffect(() => { reload(); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const logout = useCallback(async () => {
    try { await api("/portal/auth/logout", { method: "POST" }); } catch { /* ignore */ }
    setUser(null);
    router.replace("/portal/login");
  }, [router]);
  return <PortalCtx.Provider value={{ user, loading, reload, logout }}>{children}</PortalCtx.Provider>;
}

export const useStaff = () => useContext(StaffCtx);
export const usePortal = () => useContext(PortalCtx);

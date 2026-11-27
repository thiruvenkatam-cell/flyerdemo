"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { Alert, Button, Card, Field, Input, KV, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";

export default function Account() {
  const { user } = useStaff();
  const router = useRouter();
  const [v, setV] = useState({ current_password: "", new_password: "", confirm: "" });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <>
      <PageHeader title="My account" />
      <div className="grid max-w-3xl gap-4 md:grid-cols-2">
        <Card title="Profile"><KV cols={1} items={[["Name", user?.full_name], ["Email", user?.email], ["Roles", user?.roles.join(", ")]]} /></Card>
        <Card title="Change password">
          <form className="grid gap-3" onSubmit={async (e) => {
            e.preventDefault(); setErr(null);
            if (v.new_password !== v.confirm) { setErr("Passwords do not match"); return; }
            setBusy(true);
            try { await api("/auth/change-password", { body: { current_password: v.current_password, new_password: v.new_password } }); router.replace("/login"); }
            catch (x) { setErr(apiErrors(x).general); } finally { setBusy(false); }
          }}>
            {err && <Alert tone="danger">{err}</Alert>}
            <Field label="Current password"><Input type="password" autoComplete="current-password" value={v.current_password} onChange={(e) => setV({ ...v, current_password: e.target.value })} /></Field>
            <Field label="New password" hint="12+ characters with a mix of character types"><Input type="password" autoComplete="new-password" value={v.new_password} onChange={(e) => setV({ ...v, new_password: e.target.value })} /></Field>
            <Field label="Confirm new password"><Input type="password" autoComplete="new-password" value={v.confirm} onChange={(e) => setV({ ...v, confirm: e.target.value })} /></Field>
            <Button type="submit" loading={busy}>Change password</Button>
            <p className="text-xs text-muted">Changing your password signs you out of all sessions.</p>
          </form>
        </Card>
      </div>
    </>
  );
}

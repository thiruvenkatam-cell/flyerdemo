"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { AvatarUploader } from "@/components/avatar-uploader";
import { apiErrors } from "@/components/form-helpers";
import { Alert, Badge, Button, Card, Checkbox, Field, Input, PageHeader, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { usePortal } from "@/lib/auth";

export default function Profile() {
  const { user, reload } = usePortal();
  const toast = useToast();
  const router = useRouter();
  const [p, setP] = useState({ full_name: user?.full_name ?? "", phone: user?.phone ?? "", email_notifications: user?.email_notifications ?? true });
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [err, setErr] = useState<string | null>(null);
  if (!user) return null;
  return (
    <>
      <PageHeader title="Profile & preferences" />
      <div className="grid max-w-3xl gap-4 md:grid-cols-2">
        <Card title="Your details">
          <div className="mb-5 border-b border-border pb-5"><AvatarUploader name={user.full_name} src={user.avatar_url} endpoint="/portal/auth/me/avatar" onChange={reload} /></div>
          <div className="grid gap-3">
            <Field label="Email"><Input value={user.email} disabled /></Field>
            <Field label="Name"><Input value={p.full_name} onChange={(e) => setP({ ...p, full_name: e.target.value })} /></Field>
            <Field label="Phone"><Input value={p.phone} onChange={(e) => setP({ ...p, phone: e.target.value })} /></Field>
            <Checkbox label="Email me shipment and invoice updates" checked={p.email_notifications} onChange={(e) => setP({ ...p, email_notifications: e.target.checked })} />
            <Button onClick={async () => { try { await api("/portal/profile", { method: "PATCH", body: { ...p, phone: p.phone || null } }); toast("success", "Saved"); reload(); } catch (e) { toast("danger", apiErrors(e).general); } }}>Save</Button>
          </div>
          <div className="mt-4 border-t border-border pt-3 text-sm">
            <p className="mb-1 text-xs text-muted">Accounts you can access</p>
            {user.accounts.map((a) => <p key={a.customer_id}>{a.name} <Badge>{a.role}</Badge></p>)}
          </div>
        </Card>
        <Card title="Change password">
          <div className="grid gap-3">
            {err && <Alert tone="danger">{err}</Alert>}
            <input type="text" name="username" autoComplete="username" value={user.email} readOnly hidden />
            <Field label="Current password"><Input type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
            <Field label="New password" hint="12+ characters with a mix of character types"><Input type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
            <Button onClick={async () => { setErr(null); try { await api("/portal/auth/change-password", { body: pw }); router.replace("/portal/login"); } catch (e) { setErr(apiErrors(e).general); } }}>Change password</Button>
          </div>
        </Card>
      </div>
    </>
  );
}

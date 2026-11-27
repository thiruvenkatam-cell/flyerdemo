"use client";

import { Plus } from "lucide-react";
import { useState } from "react";
import { DataTable } from "@/components/data-table";
import { apiErrors } from "@/components/form-helpers";
import { Alert, Badge, Button, Card, Checkbox, Dialog, Field, Input, PageHeader, Person, Spinner, Tabs, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { useStaff } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";

type U = { id: string; avatar_url: string | null; email: string; full_name: string; phone: string | null; is_active: boolean; roles: string[]; last_login_at: string | null; locked_until: string | null };
type Role = { code: string; name: string; description: string; is_system: boolean; permissions: string[] };

export default function Users() {
  const { can, user: me } = useStaff();
  const toast = useToast();
  const [tab, setTab] = useState("users");
  const [key, setKey] = useState(0);
  const { data: roles, reload: reloadRoles } = useApi<Role[]>("/roles");
  const [edit, setEdit] = useState<U | null>(null);
  const [creating, setCreating] = useState(false);
  const [f, setF] = useState({ email: "", full_name: "", phone: "", roles: [] as string[], temporary_password: "", is_active: true });
  const [err, setErr] = useState<string | null>(null);
  const manage = can("users.manage");
  const save = async () => {
    setErr(null);
    try {
      if (creating) await api("/users", { body: { email: f.email, full_name: f.full_name, phone: f.phone || null, roles: f.roles, temporary_password: f.temporary_password } });
      else await api(`/users/${edit!.id}`, { method: "PATCH", body: { full_name: f.full_name, phone: f.phone || null, roles: f.roles, is_active: f.is_active } });
      toast("success", creating ? "User created — they must change the temporary password at first sign-in" : "User updated"); setEdit(null); setCreating(false); setKey((k) => k + 1);
    } catch (e) { setErr(apiErrors(e).general); }
  };
  return (
    <>
      <PageHeader title="User Management" crumbs={[{ label: "Administration" }, { label: "Users" }]}
        actions={manage && <Button onClick={() => { setCreating(true); setErr(null); setF({ email: "", full_name: "", phone: "", roles: [], temporary_password: "", is_active: true }); }}><Plus className="h-4 w-4" /> Add user</Button>} />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "users", label: "Employees" }, { id: "roles", label: "Roles & permissions" }]} />
      {tab === "users" ? (
        <DataTable<U> endpoint="/users" reloadKey={key} searchPlaceholder="Name or email"
          filters={[{ name: "role", label: "Role", options: (roles || []).map((r) => ({ value: r.code, label: r.name })) }]}
          columns={[
            { key: "n", header: "Name", render: (r) => <span className="font-medium"><Person name={r.full_name} src={r.avatar_url} size="sm" sub={r.email} /></span> },
            { key: "r", header: "Roles", render: (r) => <div className="flex flex-wrap gap-1">{r.roles.map((x) => <Badge key={x} tone="brand">{x.replace("_", " ")}</Badge>)}</div> },
            { key: "s", header: "Status", render: (r) => !r.is_active ? <Badge tone="danger">Suspended</Badge> : r.locked_until && new Date(r.locked_until) > new Date() ? <Badge tone="warning">Locked</Badge> : <Badge tone="success">Active</Badge> },
            { key: "l", header: "Last sign-in", mobileHidden: true, render: (r) => dateTime(r.last_login_at) },
            { key: "a", header: "", render: (r) => manage ? <div className="flex gap-1">
              <Button size="sm" variant="ghost" onClick={() => { setEdit(r); setCreating(false); setErr(null); setF({ email: r.email, full_name: r.full_name, phone: r.phone ?? "", roles: r.roles, temporary_password: "", is_active: r.is_active }); }}>Edit</Button>
              {r.locked_until && <Button size="sm" variant="ghost" onClick={async () => { await api(`/users/${r.id}/unlock`, { method: "POST" }); setKey((k) => k + 1); }}>Unlock</Button>}
              <Button size="sm" variant="ghost" onClick={async () => { await api(`/users/${r.id}/send-password-reset`, { method: "POST" }); toast("success", "Reset link queued"); }}>Reset link</Button></div> : null },
          ]} />
      ) : <RoleMatrix roles={roles} reload={reloadRoles} />}
      <Dialog open={creating || !!edit} onClose={() => { setEdit(null); setCreating(false); }} title={creating ? "Add employee" : `Edit ${edit?.full_name}`} footer={<><Button variant="secondary" onClick={() => { setEdit(null); setCreating(false); }}>Cancel</Button><Button onClick={save}>Save</Button></>}>
        <div className="grid gap-3">
          {err && <Alert tone="danger">{err}</Alert>}
          {creating && <Field label="Email" required><Input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>}
          <Field label="Full name" required><Input value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
          <Field label="Phone"><Input value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></Field>
          <fieldset><legend className="mb-1 text-[13px] font-medium">Roles</legend><div className="grid gap-1">{roles?.map((r) => (
            <Checkbox key={r.code} label={<><b>{r.name}</b> <span className="text-xs text-muted">{r.description}</span></>} checked={f.roles.includes(r.code)} disabled={r.code === "super_admin" && !can("roles.manage")}
              onChange={(e) => setF({ ...f, roles: e.target.checked ? [...f.roles, r.code] : f.roles.filter((x) => x !== r.code) })} />))}</div></fieldset>
          {creating && <Field label="Temporary password" required hint="12+ chars; user must change it at first sign-in. Share it through a separate secure channel."><Input type="password" autoComplete="new-password" value={f.temporary_password} onChange={(e) => setF({ ...f, temporary_password: e.target.value })} /></Field>}
          {!creating && edit?.id !== me?.id && <Checkbox label="Account active (unticking signs the user out everywhere)" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} />}
        </div>
      </Dialog>
    </>
  );
}

function RoleMatrix({ roles, reload }: { roles: Role[] | null; reload: () => void }) {
  const { can } = useStaff();
  const toast = useToast();
  const { data: perms } = useApi<{ code: string; description: string }[]>("/permissions");
  const [draft, setDraft] = useState<Record<string, string[]>>({});
  if (!roles || !perms) return <Spinner />;
  const editable = can("roles.manage");
  const val = (r: Role) => draft[r.code] ?? r.permissions;
  return (
    <Card bodyClassName="p-0" title="Permission matrix" actions={editable && Object.keys(draft).length > 0 && <Button size="sm" onClick={async () => {
      for (const [code, p] of Object.entries(draft)) await api(`/roles/${code}/permissions`, { method: "PUT", body: { permissions: p } });
      toast("success", "Permissions saved; affected users keep their sessions but get new permissions on next request"); setDraft({}); reload();
    }}>Save changes</Button>}>
      <div className="max-h-[70vh] overflow-auto">
        <table className="text-xs"><thead className="sticky top-0 bg-surface-2"><tr><th className="px-3 py-2 text-left">Permission</th>{roles.map((r) => <th key={r.code} className="px-2 py-2">{r.name}</th>)}</tr></thead>
          <tbody>{perms.map((p) => <tr key={p.code} className="border-t border-border"><td className="px-3 py-1.5"><code>{p.code}</code><div className="text-muted">{p.description}</div></td>
            {roles.map((r) => <td key={r.code} className="px-2 text-center"><input type="checkbox" aria-label={`${r.name}: ${p.code}`} checked={val(r).includes(p.code)} disabled={!editable || r.code === "super_admin"}
              onChange={(e) => setDraft({ ...draft, [r.code]: e.target.checked ? [...val(r), p.code] : val(r).filter((x) => x !== p.code) })} /></td>)}</tr>)}</tbody></table>
      </div>
    </Card>
  );
}

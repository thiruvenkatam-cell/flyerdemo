"use client";

import { Camera, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { apiErrors } from "@/components/form-helpers";
import { Alert, Avatar, Button, useToast } from "@/components/ui";
import { api } from "@/lib/api";

/** Upload / replace / remove the signed-in user's profile photo (PNG, JPEG or WEBP, up to 2 MB). */
export function AvatarUploader({ name, src, endpoint, onChange }: { name: string; src: string | null | undefined; endpoint: string; onChange: () => void }) {
  const toast = useToast();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const upload = async (file: File | undefined) => {
    if (!file) return;
    setErr(null);
    if (file.size > 2 * 1024 * 1024) { setErr("Choose an image of 2 MB or less."); return; }
    setBusy(true);
    const form = new FormData();
    form.append("file", file);
    try { await api(endpoint, { form }); toast("success", "Profile photo updated"); onChange(); }
    catch (e) { setErr(apiErrors(e).general); }
    finally { setBusy(false); if (input.current) input.current.value = ""; }
  };
  const remove = async () => {
    setBusy(true); setErr(null);
    try { await api(endpoint, { method: "DELETE" }); toast("success", "Profile photo removed"); onChange(); }
    catch (e) { setErr(apiErrors(e).general); } finally { setBusy(false); }
  };
  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row sm:items-center">
      <div className="relative shrink-0">
        <Avatar name={name} src={src} size="xl" />
        <button type="button" onClick={() => input.current?.click()} aria-label="Change profile photo"
          className="absolute bottom-0 right-0 inline-flex h-8 w-8 items-center justify-center rounded-full border-2 border-surface bg-brand text-white shadow-sm hover:bg-brand-600 dark:text-[#0b1020]">
          <Camera className="h-4 w-4" aria-hidden />
        </button>
      </div>
      <div className="grid gap-2 text-center sm:text-left">
        <div className="flex flex-wrap justify-center gap-2 sm:justify-start">
          <Button size="sm" variant="secondary" loading={busy} onClick={() => input.current?.click()}>{src ? "Change photo" : "Upload photo"}</Button>
          {src && <Button size="sm" variant="ghost" disabled={busy} onClick={remove}><Trash2 className="h-4 w-4" /> Remove</Button>}
        </div>
        <p className="text-xs text-muted">PNG, JPEG or WEBP, up to 2 MB. Without a photo your initials are shown.</p>
        {err && <Alert tone="danger">{err}</Alert>}
      </div>
      <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" aria-label="Profile photo file" onChange={(e) => upload(e.target.files?.[0])} />
    </div>
  );
}

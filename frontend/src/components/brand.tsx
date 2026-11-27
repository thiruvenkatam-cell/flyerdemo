"use client";

import { Moon, Sun } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

export function Logo({ href = "/", compact }: { href?: string; compact?: boolean }) {
  return (
    <Link href={href} className="flex items-center gap-2" aria-label="Flyer Worldwide Express home">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/logo.webp" alt="" width={compact ? 36 : 44} height={compact ? 36 : 44} className="rounded bg-white object-contain" />
      {!compact && (
        <span className="leading-tight">
          <span className="block text-sm font-bold tracking-wide text-brand">FLYER</span>
          <span className="block text-[11px] text-muted">Worldwide Express</span>
        </span>
      )}
    </Link>
  );
}

export function ThemeToggle() {
  const [dark, setDark] = useState(false);
  useEffect(() => setDark(document.documentElement.classList.contains("dark")), []);
  const toggle = () => {
    const next = !dark;
    document.documentElement.classList.toggle("dark", next);
    try { localStorage.setItem("fw-theme", next ? "dark" : "light"); } catch { /* storage unavailable */ }
    setDark(next);
  };
  return (
    <button onClick={toggle} aria-label={dark ? "Switch to light theme" : "Switch to dark theme"} className="rounded-md p-2 text-muted hover:bg-surface-2 hover:text-text">
      {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
    </button>
  );
}

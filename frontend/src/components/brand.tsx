"use client";

import { Moon, Sun } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { cn } from "@/lib/cn";

export function Logo({ href = "/", compact, light }: { href?: string; compact?: boolean; light?: boolean }) {
  return (
    <Link href={href} className="flex items-center gap-2.5" aria-label="Flyer Worldwide Express home">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/logo.webp" alt="" width={compact ? 36 : 42} height={compact ? 36 : 42} className="rounded-xl bg-white object-contain p-0.5 shadow-sm" />
      {!compact && (
        <span className="leading-tight">
          <span className={cn("block text-[15px] font-extrabold italic tracking-wide", light ? "text-white" : "text-brand")}>FLYER</span>
          <span className={cn("block text-[11px]", light ? "text-white/65" : "text-muted")}>Worldwide Express</span>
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
    <button onClick={toggle} aria-label={dark ? "Switch to light theme" : "Switch to dark theme"} className="rounded-full p-2.5 text-muted transition-colors hover:bg-brand-50 hover:text-brand">
      {dark ? <Sun className="h-[18px] w-[18px]" /> : <Moon className="h-[18px] w-[18px]" />}
    </button>
  );
}

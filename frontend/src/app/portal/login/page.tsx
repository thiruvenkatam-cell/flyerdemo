import Link from "next/link";
import { Suspense } from "react";
import { AuthShell, LoginForm } from "@/components/auth-forms";

export const metadata = { title: "Customer portal sign in" };

export default function Page() {
  return (
    <AuthShell title="Customer portal" subtitle="Track shipments, upload documents and contact support">
      <Suspense><LoginForm audience="portal" /></Suspense>
      <p className="mt-4 text-center text-xs text-muted">Access is by invitation from your Flyer account manager. <Link href="/" className="text-brand hover:underline">Track without signing in</Link></p>
    </AuthShell>
  );
}

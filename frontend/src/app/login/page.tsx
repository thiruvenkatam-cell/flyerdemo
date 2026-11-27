import { Suspense } from "react";
import { AuthShell, LoginForm } from "@/components/auth-forms";

export const metadata = { title: "Staff sign in" };

export default function Page() {
  return (
    <AuthShell title="Staff sign in" subtitle="Employees of Flyer Worldwide Express">
      <Suspense><LoginForm audience="staff" /></Suspense>
    </AuthShell>
  );
}

import { Suspense } from "react";
import { AuthShell, SetPasswordForm } from "@/components/auth-forms";

export const metadata = { title: "Activate portal access" };

export default function Page() {
  return (
    <AuthShell title="Activate your portal access" subtitle="Set a password to finish setting up your account.">
      <Suspense><SetPasswordForm endpoint="/portal/auth/accept-invite" passwordField="password" doneHref="/portal/login" doneText="Your portal account is ready." /></Suspense>
    </AuthShell>
  );
}

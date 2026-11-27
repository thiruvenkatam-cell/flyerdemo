import { Suspense } from "react";
import { AuthShell, SetPasswordForm } from "@/components/auth-forms";

export const metadata = { title: "Choose a new password" };

export default function Page() {
  return (
    <AuthShell title="Choose a new password">
      <Suspense><SetPasswordForm endpoint="/portal/auth/password-reset/confirm" doneHref="/portal/login" doneText="Password updated." /></Suspense>
    </AuthShell>
  );
}

import { Suspense } from "react";
import { AuthShell, SetPasswordForm } from "@/components/auth-forms";

export const metadata = { title: "Choose a new password" };

export default function Page() {
  return (
    <AuthShell title="Choose a new password">
      <Suspense><SetPasswordForm endpoint="/auth/password-reset/confirm" doneHref="/login" doneText="Password updated. All your sessions were signed out." /></Suspense>
    </AuthShell>
  );
}

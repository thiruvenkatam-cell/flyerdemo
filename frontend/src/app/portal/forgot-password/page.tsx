import { AuthShell, ForgotForm } from "@/components/auth-forms";

export const metadata = { title: "Reset password" };

export default function Page() {
  return <AuthShell title="Reset your portal password"><ForgotForm audience="portal" /></AuthShell>;
}

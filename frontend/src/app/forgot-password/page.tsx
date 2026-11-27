import { AuthShell, ForgotForm } from "@/components/auth-forms";

export const metadata = { title: "Reset password" };

export default function Page() {
  return <AuthShell title="Reset your password"><ForgotForm audience="staff" /></AuthShell>;
}

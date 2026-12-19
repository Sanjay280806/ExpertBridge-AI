import type { Metadata } from "next";

import { AuthPage } from "@/components/auth-page";
import { ForgotPasswordForm } from "@/features/auth/password-reset";

export const metadata: Metadata = { title: "Forgot your password?" };

export default function ForgotPasswordPage() {
  return (
    <AuthPage>
      <ForgotPasswordForm />
    </AuthPage>
  );
}

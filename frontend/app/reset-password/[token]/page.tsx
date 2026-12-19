import type { Metadata } from "next";

import { AuthPage } from "@/components/auth-page";
import { ResetPasswordForm } from "@/features/auth/password-reset";

export const metadata: Metadata = { title: "Choose a new password" };

export default async function ResetPasswordPage({ params }: PageProps<"/reset-password/[token]">) {
  const { token } = await params;
  return (
    <AuthPage>
      <ResetPasswordForm token={token} />
    </AuthPage>
  );
}

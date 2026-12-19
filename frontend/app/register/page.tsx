import type { Metadata } from "next";

import { AuthPage } from "@/components/auth-page";
import { RegisterForm } from "@/features/auth/new-account";

export const metadata: Metadata = { title: "Create an account" };

export default function RegisterPage() {
  return (
    <AuthPage>
      <RegisterForm />
    </AuthPage>
  );
}

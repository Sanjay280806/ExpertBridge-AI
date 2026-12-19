import type { Metadata } from "next";

import { AuthPage } from "@/components/auth-page";
import { AcceptInvitation } from "@/features/auth/new-account";

export const metadata: Metadata = { title: "Accept your invitation" };

export default async function InvitePage({ params }: PageProps<"/invite/[token]">) {
  const { token } = await params;
  return (
    <AuthPage>
      <AcceptInvitation token={token} />
    </AuthPage>
  );
}

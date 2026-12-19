import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { PrivacyView } from "@/features/privacy/privacy-view";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  return (
    <RequirePermission permission="privacy.manage">
      <PrivacyView />
    </RequirePermission>
  );
}

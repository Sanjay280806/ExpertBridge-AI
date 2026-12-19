import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { EscalationView } from "@/features/escalation/escalation-view";

export const metadata: Metadata = { title: "Escalation" };

export default function EscalationAdminPage() {
  return (
    <RequirePermission permission="escalation.manage">
      <EscalationView />
    </RequirePermission>
  );
}

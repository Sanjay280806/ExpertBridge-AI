import type { Metadata } from "next";

import { AuditView } from "@/features/audit/audit-view";
import { RequirePermission } from "@/features/auth/session";

export const metadata: Metadata = { title: "Audit log" };

export default function AuditPage() {
  return (
    <RequirePermission permission="audit.view">
      <AuditView />
    </RequirePermission>
  );
}

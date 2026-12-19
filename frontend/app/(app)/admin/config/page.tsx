import type { Metadata } from "next";

import { ConfigView } from "@/features/audit/config-view";
import { RequirePermission } from "@/features/auth/session";

export const metadata: Metadata = { title: "Configuration" };

export default function ConfigPage() {
  return (
    <RequirePermission permission="audit.view">
      <ConfigView />
    </RequirePermission>
  );
}

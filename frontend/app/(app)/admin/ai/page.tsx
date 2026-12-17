import type { Metadata } from "next";

import { AIHealthView } from "@/features/admin/ai-health-view";
import { RequirePermission } from "@/features/auth/session";

export const metadata: Metadata = { title: "AI health" };

export default function AIHealthPage() {
  return (
    <RequirePermission permission="system.view">
      <AIHealthView />
    </RequirePermission>
  );
}

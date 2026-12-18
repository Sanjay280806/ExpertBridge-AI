import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { ModulesAdminView } from "@/features/learning-admin/modules-admin-view";

export const metadata: Metadata = { title: "Learning content" };

export default function LearningAdminPage() {
  return (
    <RequirePermission permission="learning.manage">
      <ModulesAdminView />
    </RequirePermission>
  );
}

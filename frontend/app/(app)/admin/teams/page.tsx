import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { TeamsView } from "@/features/people-admin/teams-view";

export const metadata: Metadata = { title: "Teams" };

export default function TeamsAdminPage() {
  return (
    <RequirePermission permission="users.manage">
      <TeamsView />
    </RequirePermission>
  );
}

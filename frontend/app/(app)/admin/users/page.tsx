import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { PeopleAdminView } from "@/features/people-admin/people-admin-view";

export const metadata: Metadata = { title: "People" };

export default function PeopleAdminPage() {
  return (
    <RequirePermission permission="users.manage">
      <PeopleAdminView />
    </RequirePermission>
  );
}

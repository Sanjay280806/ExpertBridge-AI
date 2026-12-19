import type { Metadata } from "next";

import { AnnouncementsAdmin } from "@/features/announcements/announcements-admin";
import { RequirePermission } from "@/features/auth/session";

export const metadata: Metadata = { title: "Announcements" };

export default function AnnouncementsAdminPage() {
  return (
    <RequirePermission permission="announcements.manage">
      <AnnouncementsAdmin />
    </RequirePermission>
  );
}

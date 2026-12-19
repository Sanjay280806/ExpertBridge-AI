import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { SessionsView } from "@/features/sessions/sessions-view";

export const metadata: Metadata = { title: "Sessions" };

export default function SessionsPage() {
  return (
    <RequirePermission permission={["mentors.request", "mentoring.provide"]}>
      <SessionsView />
    </RequirePermission>
  );
}

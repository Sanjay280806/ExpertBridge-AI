import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { TeamView } from "@/features/escalation/team-view";

export const metadata: Metadata = { title: "My team" };

export default function TeamLeadPage() {
  return (
    <RequirePermission permission="team.lead">
      <TeamView />
    </RequirePermission>
  );
}

import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { MentoringView } from "@/features/mentors/mentoring-view";

export const metadata: Metadata = { title: "Mentoring" };

export default function MentoringPage() {
  return (
    <RequirePermission permission="mentoring.provide">
      <MentoringView />
    </RequirePermission>
  );
}

import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { AssignView } from "@/features/learning-assign/assign-view";

export const metadata: Metadata = { title: "Assign learning" };

export default function AssignLearningPage() {
  return (
    <RequirePermission permission="learning.assign">
      <AssignView />
    </RequirePermission>
  );
}

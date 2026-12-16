import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { MentorQueueView } from "@/features/tickets/ticket-pages";

export const metadata: Metadata = { title: "Mentor queue" };

export default function QueuePage() {
  return (
    <RequirePermission permission="tickets.work">
      <MentorQueueView />
    </RequirePermission>
  );
}

import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { MyTicketsView } from "@/features/tickets/ticket-pages";

export const metadata: Metadata = { title: "My tickets" };

export default function TicketsPage() {
  return (
    <RequirePermission permission="tickets.create">
      <MyTicketsView />
    </RequirePermission>
  );
}

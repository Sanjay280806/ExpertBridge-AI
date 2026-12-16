import type { Metadata } from "next";

import { TicketView } from "@/features/tickets/ticket-view";

export const metadata: Metadata = { title: "Ticket" };

export default async function TicketPage({ params }: PageProps<"/tickets/[id]">) {
  const { id } = await params;
  return <TicketView id={id} />;
}

import type { Message } from "@/types/api";

/**
 * A notice about a ticket from this conversation, or the mentor's resolution (decision D13). They
 * are for the employee only and never AI output, so the chat's own logic (the unanswered question,
 * asking again, editing the latest question) leaves them out.
 */
export function isFromTicket(message: Message): boolean {
  return (
    message.kind === "ticket_update" ||
    message.kind === "ticket_resolution" ||
    message.sender_type === "mentor"
  );
}

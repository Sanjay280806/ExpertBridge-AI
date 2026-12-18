"use client";

import { LifeBuoy, UserRound } from "lucide-react";
import Link from "next/link";

import { Markdown } from "@/components/markdown";
import { Badge } from "@/components/ui/badge";
import { TicketStatus } from "@/features/tickets/ticket-list";
import { formatDateTime } from "@/lib/format";
import type { Message } from "@/types/api";

function TicketLink({ message }: { message: Message }) {
  if (!message.ticket_id) return null;
  return (
    <Link
      href={`/tickets/${message.ticket_id}`}
      className="font-medium text-primary underline underline-offset-3"
    >
      Open ticket {message.ticket_number}
    </Link>
  );
}

/** One line about a ticket's status, as it was when the line was added. */
export function TicketNotice({ message }: { message: Message }) {
  return (
    <section
      aria-label="Ticket update"
      className="flex flex-wrap items-center gap-x-2 gap-y-1.5 rounded-lg border bg-card px-3 py-2 text-sm"
    >
      <LifeBuoy aria-hidden className="size-4 shrink-0 text-muted-foreground" />
      <p className="min-w-0 flex-1 wrap-break-word">{message.content}</p>
      {message.ticket_status && <TicketStatus status={message.ticket_status} />}
      <TicketLink message={message} />
      <time dateTime={message.created_at} className="text-xs text-muted-foreground">
        {formatDateTime(message.created_at)}
      </time>
    </section>
  );
}

/**
 * The mentor's resolution of a ticket. A person wrote it, so it never has the AI's labels or
 * controls: no evidence label, sources, rating or report.
 */
export function MentorAnswer({ message }: { message: Message }) {
  return (
    <article
      aria-label="Answer from a senior employee"
      className="rounded-xl border border-person/20 bg-person-soft"
    >
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 pt-3 text-sm">
        <span className="flex items-center gap-1.5 font-semibold text-person">
          <UserRound aria-hidden className="size-4" />
          {message.sender_name ? `Senior employee · ${message.sender_name}` : "Senior employee"}
        </span>
        <Badge variant="outline" className="border-person/30 bg-card text-person">
          Human answer
        </Badge>
        <time dateTime={message.created_at} className="ml-auto text-xs text-muted-foreground">
          {formatDateTime(message.created_at)}
        </time>
      </header>
      <p className="px-4 pt-1 text-xs text-muted-foreground">
        The resolution of ticket {message.ticket_number}, written by a person, not by the AI.
      </p>
      <div className="px-4 py-3">
        <Markdown keepLines>{message.content}</Markdown>
      </div>
      {message.ticket_id && (
        <footer className="border-t border-person/15 px-4 py-2.5 text-sm">
          <TicketLink message={message} />
        </footer>
      )}
    </article>
  );
}

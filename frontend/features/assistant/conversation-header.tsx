"use client";

import { Archive, ArchiveRestore, LifeBuoy, MessagesSquare, Pencil } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EscalateDialog } from "@/features/tickets/escalate-dialog";
import { TicketStatus } from "@/features/tickets/ticket-list";
import { errorMessage } from "@/lib/api";
import type { ConversationDetail, LinkedTicket } from "@/types/api";

import { useUpdateConversation } from "./queries";

/** The title of a conversation, with rename, archive and restore. Only the owner sees the page. */
export function ConversationHeader({
  id,
  conversation,
}: {
  id: string;
  conversation?: ConversationDetail;
}) {
  const update = useUpdateConversation(id);
  const [renaming, setRenaming] = useState(false);
  const title = conversation?.title ?? "Conversation";
  const archived = conversation?.status === "archived";

  const change = (changes: Parameters<typeof update.mutateAsync>[0], done: string) =>
    update
      .mutateAsync(changes)
      .then(() => {
        toast.success(done);
        return true;
      })
      .catch((error: unknown) => {
        toast.error(errorMessage(error));
        return false;
      });

  if (renaming) {
    return (
      <RenameForm
        title={title}
        busy={update.isPending}
        onCancel={() => setRenaming(false)}
        onSave={async (value) => {
          if (await change({ title: value }, "Conversation renamed")) setRenaming(false);
        }}
      />
    );
  }
  return (
    <div className="mb-5 flex flex-wrap items-start gap-x-3 gap-y-2">
      <h1 className="min-w-0 flex-1 text-lg font-semibold wrap-break-word">
        {title}
        {archived && (
          <Badge variant="outline" className="ml-2 align-middle">
            Archived
          </Badge>
        )}
      </h1>
      {conversation && (
        <div className="flex flex-wrap gap-1">
          {/* Any conversation can be escalated, whatever the AI answered (slice 3.2). */}
          <EscalateDialog
            label="Share with a mentor"
            variant="outline"
            icon={MessagesSquare}
            conversationId={id}
          />
          <Button variant="ghost" size="sm" onClick={() => setRenaming(true)}>
            <Pencil aria-hidden /> Rename
          </Button>
          {archived ? (
            <Button
              variant="outline"
              size="sm"
              disabled={update.isPending}
              onClick={() => void change({ status: "active" }, "Conversation restored")}
            >
              <ArchiveRestore aria-hidden /> Restore
            </Button>
          ) : (
            <Button
              variant="ghost"
              size="sm"
              disabled={update.isPending}
              onClick={() => void change({ status: "archived" }, "Conversation archived")}
            >
              <Archive aria-hidden /> Archive
            </Button>
          )}
        </div>
      )}
      <LinkedTickets tickets={conversation?.tickets ?? []} />
    </div>
  );
}

/**
 * The tickets made from this conversation, with their status and mentor now. The notices in the
 * chat only follow changes of status, so this is where a hand-over to another mentor shows.
 */
function LinkedTickets({ tickets }: { tickets: LinkedTicket[] }) {
  if (tickets.length === 0) return null;
  return (
    <ul aria-label="Tickets from this conversation" className="flex w-full flex-col gap-1.5">
      {tickets.map((ticket) => (
        <li key={ticket.id} className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
          <LifeBuoy aria-hidden className="size-4 shrink-0 text-muted-foreground" />
          {/* Titles are free text, so a long word must wrap rather than widen the page. */}
          <Link
            href={`/tickets/${ticket.id}`}
            className="min-w-0 font-medium wrap-break-word text-primary underline-offset-3 hover:underline"
          >
            <span className="font-mono">{ticket.ticket_number}</span> {ticket.title}
          </Link>
          <TicketStatus status={ticket.status} />
          {ticket.assigned_to && (
            <span className="text-muted-foreground">with {ticket.assigned_to.name}</span>
          )}
        </li>
      ))}
    </ul>
  );
}

function RenameForm({
  title,
  busy,
  onSave,
  onCancel,
}: {
  title: string;
  busy: boolean;
  onSave: (title: string) => void;
  onCancel: () => void;
}) {
  const [value, setValue] = useState(title);
  const trimmed = value.trim();
  return (
    <form
      aria-label="Rename conversation"
      className="mb-5 flex flex-wrap items-center gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (trimmed) onSave(trimmed);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") onCancel();
      }}
    >
      <label htmlFor="conversation-title" className="sr-only">
        Conversation name
      </label>
      <Input
        id="conversation-title"
        value={value}
        maxLength={200}
        autoFocus
        onChange={(event) => setValue(event.target.value)}
        className="min-w-0 flex-1"
      />
      <Button type="submit" size="sm" disabled={!trimmed || busy}>
        Save
      </Button>
      <Button type="button" variant="ghost" size="sm" onClick={onCancel}>
        Cancel
      </Button>
    </form>
  );
}

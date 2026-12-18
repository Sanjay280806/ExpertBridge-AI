"use client";

import { Archive, ArchiveRestore, MessagesSquare, Pencil } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EscalateDialog } from "@/features/tickets/escalate-dialog";
import { errorMessage } from "@/lib/api";
import type { Conversation } from "@/types/api";

import { useUpdateConversation } from "./queries";

/** The title of a conversation, with rename, archive and restore. Only the owner sees the page. */
export function ConversationHeader({
  id,
  conversation,
}: {
  id: string;
  conversation?: Conversation;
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
    </div>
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

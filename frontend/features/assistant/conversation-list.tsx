"use client";

import { Search } from "lucide-react";
import Link from "next/link";
import { useDeferredValue, useState } from "react";

import { ErrorState, LoadingRows, LoadMore } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Conversation } from "@/types/api";

import { useConversations } from "./queries";

/** The user's own conversations, with search and a separate list of archived ones. */
export function ConversationList({
  currentId,
  idPrefix,
}: {
  currentId?: string;
  idPrefix: string;
}) {
  const [status, setStatus] = useState<Conversation["status"]>("active");
  const [typed, setTyped] = useState("");
  const search = useDeferredValue(typed.trim().slice(0, 100));

  return (
    <div className="flex flex-col gap-2">
      <div className="relative">
        <label htmlFor={`${idPrefix}-search`} className="sr-only">
          Search your conversations
        </label>
        <Search
          aria-hidden
          className="pointer-events-none absolute top-1/2 left-2 size-4 -translate-y-1/2 text-muted-foreground"
        />
        <Input
          id={`${idPrefix}-search`}
          type="search"
          placeholder="Search"
          maxLength={100}
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
          className="h-8 pl-8 text-sm"
        />
      </div>
      <div role="group" aria-label="Which conversations" className="flex gap-1 text-xs">
        {(["active", "archived"] as const).map((value) => (
          <button
            key={value}
            type="button"
            aria-pressed={status === value}
            onClick={() => setStatus(value)}
            className={cn(
              "rounded-md px-2 py-1 outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
              status === value
                ? "bg-accent font-medium text-accent-foreground"
                : "text-muted-foreground hover:bg-muted",
            )}
          >
            {value === "active" ? "Current" : "Archived"}
          </button>
        ))}
      </div>
      <Rows currentId={currentId} status={status} search={search} />
    </div>
  );
}

function Rows({
  currentId,
  status,
  search,
}: {
  currentId?: string;
  status: Conversation["status"];
  search: string;
}) {
  const list = useConversations({ status, search });
  if (list.isPending) return <LoadingRows rows={3} />;
  if (!list.data) return <ErrorState error={list.error} onRetry={() => list.refetch()} />;

  const conversations = list.data.pages.flatMap((page) => page.items);
  if (conversations.length === 0) {
    return (
      <p className="px-2 py-1 text-sm text-muted-foreground">
        {search
          ? "No conversation matches your search."
          : status === "archived"
            ? "No archived conversations."
            : "Nothing here yet. Your questions are saved, and only you can see them."}
      </p>
    );
  }
  return (
    <nav aria-label={status === "archived" ? "Archived conversations" : "Your conversations"}>
      <ul className="space-y-0.5">
        {conversations.map(({ id, title, updated_at, escalated }) => (
          <li key={id}>
            <Link
              href={`/assistant/${id}`}
              aria-current={id === currentId ? "page" : undefined}
              className={cn(
                "block rounded-lg px-2 py-1.5 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                id === currentId ? "bg-accent text-accent-foreground" : "hover:bg-muted",
              )}
            >
              <span className="line-clamp-2 wrap-break-word">{title}</span>
              <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted-foreground">
                <span>
                  <span className="sr-only">Last activity </span>
                  {formatDateTime(updated_at)}
                </span>
                {escalated && (
                  <Badge variant="outline" className="h-4 px-1.5 text-[0.65rem]">
                    Sent to a mentor
                  </Badge>
                )}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <LoadMore list={list} label="Show more" className="mt-1" />
    </nav>
  );
}

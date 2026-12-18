"use client";

import {
  Archive,
  Ban,
  CircleCheck,
  CircleDot,
  CircleQuestionMark,
  ChevronsUp,
  Clock,
  FilePen,
  type LucideIcon,
  RotateCcw,
  Send,
  UserCheck,
  CircleX,
} from "lucide-react";
import Link from "next/link";
import { type ReactNode, useState } from "react";

import { ErrorState, LoadingRows, Pager } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { TicketPriority, TicketStatus as Status, TicketSummary } from "@/types/api";

import { type TicketFilters, TICKETS_PER_PAGE, type TicketView, useTickets } from "./queries";

// Every status has a label and an icon, so it never depends on colour alone.
export const STATUS: Record<Status, { label: string; icon: LucideIcon; className: string }> = {
  draft: { label: "Draft", icon: FilePen, className: "bg-secondary text-secondary-foreground" },
  submitted: {
    label: "Submitted",
    icon: Send,
    className: "bg-secondary text-secondary-foreground",
  },
  open: {
    label: "Waiting for a mentor",
    icon: CircleDot,
    className: "bg-warning-soft text-warning",
  },
  assigned: {
    label: "Assigned",
    icon: UserCheck,
    className: "bg-secondary text-secondary-foreground",
  },
  in_progress: { label: "In progress", icon: Clock, className: "bg-ai-soft text-ai" },
  waiting_for_employee: {
    label: "Waiting for the employee",
    icon: CircleQuestionMark,
    className: "bg-warning-soft text-warning",
  },
  resolved: { label: "Resolved", icon: CircleCheck, className: "bg-success-soft text-success" },
  closed: { label: "Closed", icon: Archive, className: "bg-secondary text-secondary-foreground" },
  reopened: { label: "Reopened", icon: RotateCcw, className: "bg-warning-soft text-warning" },
  cancelled: { label: "Cancelled", icon: CircleX, className: "bg-secondary text-muted-foreground" },
  rejected: { label: "Rejected", icon: Ban, className: "bg-destructive/10 text-destructive" },
};

export function TicketStatus({ status }: { status: Status }) {
  const {
    label,
    icon: Icon,
    className,
  } = STATUS[status] ?? {
    label: status.replaceAll("_", " "),
    icon: CircleDot,
    className: "",
  };
  return (
    <Badge className={className}>
      <Icon aria-hidden /> {label}
    </Badge>
  );
}

export const PRIORITY_LABEL: Record<TicketPriority, string> = {
  low: "Low priority",
  normal: "Normal priority",
  high: "High priority",
  urgent: "Urgent",
};

export function TicketPriorityLabel({ priority }: { priority: TicketPriority }) {
  const important = priority === "high" || priority === "urgent";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 text-xs",
        important ? "font-medium text-destructive" : "text-muted-foreground",
      )}
    >
      {important && <ChevronsUp aria-hidden className="size-3.5" />}
      {PRIORITY_LABEL[priority]}
    </span>
  );
}

/** One row for each ticket. Employees see who helps them; mentors see who asked. */
export function TicketRows({
  tickets,
  showCreator = false,
}: {
  tickets: TicketSummary[];
  showCreator?: boolean;
}) {
  return (
    <ul className="divide-y rounded-xl border bg-card">
      {tickets.map((ticket) => {
        const person = showCreator
          ? `From ${ticket.created_by.name}`
          : ticket.assigned_to
            ? `With ${ticket.assigned_to.name}`
            : null;
        return (
          <li key={ticket.id}>
            <Link
              href={`/tickets/${ticket.id}`}
              className="flex flex-wrap items-center gap-x-4 gap-y-1.5 rounded-xl px-4 py-3 outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <span className="min-w-0 flex-1 basis-64">
                <span className="block truncate font-medium">{ticket.title}</span>
                <span className="text-xs text-muted-foreground">
                  <span className="font-mono">{ticket.ticket_number}</span>
                  {person && ` · ${person}`}
                  {ticket.category && ` · ${ticket.category.name}`}
                  {` · ${formatDateTime(showCreator ? ticket.created_at : ticket.updated_at)}`}
                </span>
              </span>
              {ticket.priority !== "normal" && <TicketPriorityLabel priority={ticket.priority} />}
              <TicketStatus status={ticket.status} />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

type ListProps = {
  view: TicketView;
  empty: ReactNode;
  filters?: TicketFilters;
  /** Shown instead of `empty` when filters are set and nothing matches. */
  noMatch?: ReactNode;
};

export function TicketList({ view, empty, filters = {}, noMatch }: ListProps) {
  const [offset, setOffset] = useState(0);
  // A change of filters starts again on the first page.
  const key = JSON.stringify(filters);
  const [shownKey, setShownKey] = useState(key);
  if (key !== shownKey) {
    setShownKey(key);
    setOffset(0);
  }
  const tickets = useTickets(view, key === shownKey ? offset : 0, filters);

  if (tickets.isPending) return <LoadingRows />;
  // When only a refresh fails, the last list stays.
  if (!tickets.data) {
    return <ErrorState error={tickets.error} onRetry={() => tickets.refetch()} />;
  }
  const { items, total } = tickets.data;
  if (total === 0) return noMatch ?? empty;
  return (
    <>
      <TicketRows tickets={items} showCreator={view !== "mine"} />
      <Pager offset={offset} limit={TICKETS_PER_PAGE} total={total} onChange={setOffset} />
    </>
  );
}

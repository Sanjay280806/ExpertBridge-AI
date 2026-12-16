"use client";

import {
  CircleCheck,
  CircleDot,
  ChevronsUp,
  Clock,
  type LucideIcon,
  UserCheck,
} from "lucide-react";
import Link from "next/link";
import { type ReactNode, useState } from "react";

import { ErrorState, LoadingRows, Pager } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { TicketPriority, TicketSummary } from "@/types/api";

import { TICKETS_PER_PAGE, type TicketView, useTickets } from "./queries";

// Slice 3.1 adds the other statuses from the plan.
const STATUS: Record<string, { label: string; icon: LucideIcon; className: string }> = {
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
  resolved: { label: "Resolved", icon: CircleCheck, className: "bg-success-soft text-success" },
};

export function TicketStatus({ status }: { status: string }) {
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

const PRIORITY_LABEL: Record<TicketPriority, string> = {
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

export function TicketList({ view, empty }: { view: TicketView; empty: ReactNode }) {
  const [offset, setOffset] = useState(0);
  const tickets = useTickets(view, offset);

  if (tickets.isPending) return <LoadingRows />;
  if (tickets.isError) {
    return <ErrorState error={tickets.error} onRetry={() => tickets.refetch()} />;
  }
  const { items, total } = tickets.data;
  if (total === 0) return empty;
  return (
    <>
      <TicketRows tickets={items} showCreator={view !== "mine"} />
      <Pager offset={offset} limit={TICKETS_PER_PAGE} total={total} onChange={setOffset} />
    </>
  );
}

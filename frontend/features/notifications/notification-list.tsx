"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  Check,
  ChevronsUp,
  CircleCheck,
  CircleQuestionMark,
  type LucideIcon,
  RefreshCw,
  Reply,
  RotateCcw,
  UserCheck,
  GraduationCap,
  Users,
} from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { AppNotification, NotificationType } from "@/types/api";

import { useMarkRead } from "./queries";

const TYPES: Record<NotificationType, { label: string; icon: LucideIcon }> = {
  ticket_assigned: { label: "Ticket assigned", icon: UserCheck },
  ticket_urgent: { label: "Urgent ticket", icon: ChevronsUp },
  ticket_reply: { label: "New reply", icon: Reply },
  ticket_information_requested: { label: "Information requested", icon: CircleQuestionMark },
  ticket_status_changed: { label: "Status changed", icon: RefreshCw },
  ticket_resolved: { label: "Ticket resolved", icon: CircleCheck },
  ticket_reopened: { label: "Ticket reopened", icon: RotateCcw },
  learning_assigned: { label: "Learning", icon: GraduationCap },
  mentor_request_received: { label: "Mentor request", icon: Users },
  mentor_request_accepted: { label: "New mentor", icon: UserCheck },
  mentor_request_declined: { label: "Mentor request", icon: Users },
};

/** The page a notification opens. That page checks access again. */
export function notificationHref({ type, target_type, target_id }: AppNotification): string {
  if (target_type === "learning_module") return `/learning/modules/${target_id}`;
  // A mentor answers on Mentoring; the junior reads the answer on Find a mentor.
  if (target_type === "mentor_request") {
    return type === "mentor_request_received" ? "/mentoring" : "/mentors";
  }
  return `/tickets/${target_id}`;
}

type Props = {
  notifications: AppNotification[];
  /** Told when one is opened, for example to close the panel around the list. */
  onOpen?: () => void;
  /** For a list of unread ones only: a row disappears when it is marked as read. */
  unreadOnly?: boolean;
};

/** One row for each notification. A click opens its ticket and marks it as read. */
export function NotificationRows({ notifications, onOpen, unreadOnly = false }: Props) {
  const queryClient = useQueryClient();
  const markRead = useMarkRead();
  return (
    <ul className="divide-y rounded-xl border bg-card">
      {notifications.map((notification) => {
        const { id, title, body, target_id, created_at } = notification;
        const unread = notification.read_at === null;
        const { label, icon: Icon } = TYPES[notification.type] ?? { label: "Update", icon: Bell };
        return (
          <li key={id} className="flex items-start gap-1 pr-2">
            <Link
              href={notificationHref(notification)}
              className="min-w-0 flex-1 rounded-xl px-4 py-3 text-sm outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
              onClick={() => {
                if (unread) markRead.mutate(id);
                // The ticket may be the page that is open already, which a link does not reload.
                void queryClient.invalidateQueries({ queryKey: ["tickets", target_id] });
                onOpen?.();
              }}
            >
              <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-1">
                  <Icon aria-hidden className="size-3.5" /> {label}
                </span>
                <time dateTime={created_at}>{formatDateTime(created_at)}</time>
                {unread && <Badge>Unread</Badge>}
              </span>
              <span className={cn("mt-1 block wrap-break-word", unread && "font-semibold")}>
                {title}
              </span>
              <span className="block wrap-break-word text-muted-foreground">{body}</span>
            </Link>
            {unread && (
              <Button
                variant="ghost"
                size="icon"
                className="mt-2"
                aria-label={`Mark as read: ${title}`}
                title="Mark as read"
                disabled={markRead.isPending && markRead.variables === id}
                onClick={(event) => {
                  // This button disappears, so keyboard users continue on the same row. When the
                  // row disappears too, on the one beside it, or else at the start of this part.
                  const row = event.currentTarget.closest("li");
                  const beside = row?.nextElementSibling ?? row?.previousElementSibling;
                  const link = (unreadOnly ? beside : row)?.querySelector("a");
                  (link ?? row?.closest<HTMLElement>("[data-notifications]"))?.focus();
                  markRead.mutate(id);
                }}
              >
                <Check aria-hidden />
              </Button>
            )}
          </li>
        );
      })}
    </ul>
  );
}

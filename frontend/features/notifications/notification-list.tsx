"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  BadgeCheck,
  Bell,
  BookText,
  CalendarCheck,
  CalendarClock,
  CalendarX,
  Check,
  ChevronsUp,
  CircleCheck,
  CircleQuestionMark,
  ClipboardCheck,
  Flag,
  Inbox,
  type LucideIcon,
  RefreshCw,
  Reply,
  RotateCcw,
  UserCheck,
  GraduationCap,
  KeyRound,
  Megaphone,
  Users,
} from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { isAnswering } from "@/features/assistant/queries";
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
  password_reset_requested: { label: "Password reset", icon: KeyRound },
  password_changed: { label: "Password changed", icon: KeyRound },
  mentor_assigned: { label: "New mentor", icon: UserCheck },
  mentee_assigned: { label: "New mentee", icon: Users },
  announcement: { label: "Announcement", icon: Megaphone },
  session_requested: { label: "Session request", icon: CalendarClock },
  session_proposed: { label: "New time proposed", icon: CalendarClock },
  session_confirmed: { label: "Session confirmed", icon: CalendarCheck },
  session_declined: { label: "Session declined", icon: CalendarX },
  session_cancelled: { label: "Session cancelled", icon: CalendarX },
  article_submitted: { label: "Article to review", icon: Inbox },
  article_reviewed: { label: "Article reviewed", icon: BadgeCheck },
  article_assigned: { label: "Article given to you", icon: BookText },
  article_flagged: { label: "Article reported", icon: Flag },
  answer_reviewed: { label: "AI answer reviewed", icon: ClipboardCheck },
};

/** The page that each one opens, and the name of its data. */
const TARGETS: Record<AppNotification["target_type"], { page: string; data: string }> = {
  ticket: { page: "/tickets", data: "tickets" },
  article: { page: "/articles", data: "articles" },
  conversation: { page: "/assistant", data: "conversations" },
  learning_module: { page: "/learning/modules", data: "learning" },
  mentor_request: { page: "/mentors", data: "mentors" },
  user: { page: "/admin/users", data: "people" },
  announcement: { page: "/", data: "dashboard" },
  mentoring_session: { page: "/sessions", data: "sessions" },
};

/** The page a notification opens. That page checks access again. */
export function notificationHref({ type, target_type, target_id }: AppNotification): string {
  if (target_type === "learning_module") return `/learning/modules/${target_id}`;
  // A mentor answers on Mentoring; the junior reads the answer on Find a mentor.
  if (target_type === "mentor_request") {
    return type === "mentor_request_received" ? "/mentoring" : "/mentors";
  }
  // Administrators handle a reset request on People; a changed password is your own.
  if (target_type === "user") {
    if (type === "mentor_assigned") return `/mentors/${target_id}`;
    if (type === "mentee_assigned") return "/mentoring";
    return type === "password_reset_requested" ? "/admin/users" : "/profile";
  }
  // Announcements stay on everyone's home page while they show.
  if (target_type === "announcement") return "/";
  if (target_type === "mentoring_session") return "/sessions";
  return `${TARGETS[target_type].page}/${target_id}`;
}

type Props = {
  notifications: AppNotification[];
  /** Told when one is opened, for example to close the panel around the list. */
  onOpen?: () => void;
  /** For a list of unread ones only: a row disappears when it is marked as read. */
  unreadOnly?: boolean;
};

/** One row for each notification. A click opens what it is about and marks it as read. */
export function NotificationRows({ notifications, onOpen, unreadOnly = false }: Props) {
  const queryClient = useQueryClient();
  const markRead = useMarkRead();
  return (
    <ul className="divide-y rounded-xl border bg-card">
      {notifications.map((notification) => {
        const { id, title, body, target_type, target_id, created_at } = notification;
        const unread = notification.read_at === null;
        const { label, icon: Icon } = TYPES[notification.type] ?? { label: "Update", icon: Bell };
        const { data } = TARGETS[target_type];
        return (
          <li key={id} className="flex items-start gap-1 pr-2">
            <Link
              href={notificationHref(notification)}
              className="min-w-0 flex-1 rounded-xl px-4 py-3 text-sm outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
              onClick={() => {
                if (unread) markRead.mutate(id);
                // It may be the page that is open already, which a link does not reload. A chat is
                // left alone while an answer is written, and is read again when that ends.
                if (target_type !== "conversation" || !isAnswering(queryClient)) {
                  void queryClient.invalidateQueries({
                    queryKey:
                      target_type === "article" || target_type === "mentoring_session"
                        ? [data]
                        : [data, target_id],
                  });
                }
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

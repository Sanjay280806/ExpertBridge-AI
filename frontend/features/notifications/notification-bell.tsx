"use client";

import { Bell, CheckCheck } from "lucide-react";
import Link from "next/link";
import { Popover } from "radix-ui";
import { useState } from "react";

import { ErrorState, LoadingRows } from "@/components/states";
import { Button } from "@/components/ui/button";

import { NotificationRows } from "./notification-list";
import { useMarkAllRead, useNotifications, useUnreadCount } from "./queries";

const NEWEST = 5;

/** The bell in the app shell, with the number of unread notifications and the newest ones. */
export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const unread = useUnreadCount() ?? 0;
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <Button
          variant="ghost"
          size="icon-lg"
          className="relative"
          aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        >
          <Bell aria-hidden />
          {unread > 0 && (
            <span
              aria-hidden
              className="absolute -top-0.5 -right-0.5 min-w-4.5 rounded-full bg-primary px-1 text-center text-[0.6875rem] leading-4.5 font-semibold text-primary-foreground tabular-nums"
            >
              {unread > 99 ? "99+" : unread}
            </span>
          )}
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          aria-label="Newest notifications"
          data-notifications
          align="start"
          sideOffset={6}
          collisionPadding={12}
          className="z-50 flex max-h-[min(36rem,var(--radix-popover-content-available-height))] w-[min(24rem,calc(100vw-1.5rem))] flex-col gap-3 rounded-xl border bg-popover p-3 text-popover-foreground shadow-lg outline-none"
        >
          <Newest onClose={() => setOpen(false)} />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function Newest({ onClose }: { onClose: () => void }) {
  const notifications = useNotifications({ limit: NEWEST });
  const { data } = notifications;
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-semibold">Notifications</h2>
        {data && data.unread > 0 && <MarkAllRead />}
      </div>
      {/* The rows scroll, so both links around them stay in reach on a small screen. */}
      <div className="min-h-0 flex-1 overflow-y-auto">
        {notifications.isPending ? (
          <LoadingRows rows={3} />
        ) : !data ? (
          <ErrorState error={notifications.error} onRetry={() => notifications.refetch()} />
        ) : data.items.length === 0 ? (
          <p className="rounded-lg border border-dashed px-4 py-6 text-center text-sm text-muted-foreground">
            No notifications yet. News about your tickets and articles appears here.
          </p>
        ) : (
          <NotificationRows notifications={data.items} onOpen={onClose} />
        )}
      </div>
      <Button asChild variant="outline" className="w-full">
        <Link href="/notifications" onClick={onClose}>
          View all notifications
        </Link>
      </Button>
    </>
  );
}

export function MarkAllRead() {
  const markAll = useMarkAllRead();
  return (
    <Button
      variant="ghost"
      size="sm"
      disabled={markAll.isPending}
      onClick={(event) => {
        // This button disappears, so keyboard users continue at the start of the same part.
        event.currentTarget.closest<HTMLElement>("[data-notifications]")?.focus();
        markAll.mutate();
      }}
    >
      <CheckCheck aria-hidden /> Mark all as read
    </Button>
  );
}

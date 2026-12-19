"use client";

import { BellOff, CheckCheck } from "lucide-react";
import { useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader, Pager } from "@/components/states";
import { Button } from "@/components/ui/button";
import { T, useT } from "@/lib/i18n";
import type { NotificationPreference } from "@/types/api";

import { MarkAllRead } from "./notification-bell";
import { NotificationRows } from "./notification-list";
import {
  NOTIFICATIONS_PER_PAGE,
  useNotifications,
  usePreferences,
  useSavePreference,
  useUnreadCount,
} from "./queries";

/** The notification centre (spec section 7.12): the full list, and what to be told about. */
export function NotificationsView() {
  const unread = useUnreadCount() ?? 0;
  const [unreadOnly, setUnreadOnly] = useState(false);
  const t = useT();
  return (
    <div tabIndex={-1} data-notifications className="outline-none">
      <PageHeader
        title="Notifications"
        description="News about your tickets and articles. Open one to go there."
        action={unread > 0 ? <MarkAllRead /> : undefined}
      />
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-8 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <section aria-label="Your notifications" className="space-y-4">
          <div role="group" aria-label="Show" className="flex gap-2">
            <Button
              variant={unreadOnly ? "outline" : "secondary"}
              aria-pressed={!unreadOnly}
              onClick={() => setUnreadOnly(false)}
            >
              {t("All")}
            </Button>
            <Button
              variant={unreadOnly ? "secondary" : "outline"}
              aria-pressed={unreadOnly}
              onClick={() => setUnreadOnly(true)}
            >
              {t("Unread ({count})", { count: unread })}
            </Button>
          </div>
          {/* Another filter starts again on the first page. */}
          <NotificationList key={String(unreadOnly)} unreadOnly={unreadOnly} />
        </section>
        <Preferences />
      </div>
    </div>
  );
}

function NotificationList({ unreadOnly }: { unreadOnly: boolean }) {
  const [offset, setOffset] = useState(0);
  const notifications = useNotifications({ unreadOnly, offset });
  const { data } = notifications;

  // Marking the last ones on a page as read can leave it empty, so go back to one with items.
  if (data && !notifications.isPlaceholderData && offset > 0 && offset >= data.total) {
    setOffset(
      Math.max(0, Math.ceil(data.total / NOTIFICATIONS_PER_PAGE) - 1) * NOTIFICATIONS_PER_PAGE,
    );
  }
  if (notifications.isPending) return <LoadingRows rows={4} />;
  if (!data) {
    return <ErrorState error={notifications.error} onRetry={() => notifications.refetch()} />;
  }
  if (data.total === 0) {
    return unreadOnly ? (
      <EmptyState icon={CheckCheck} title="Nothing unread">
        You have read all your notifications.
      </EmptyState>
    ) : (
      <EmptyState icon={BellOff} title="No notifications yet">
        When something happens on one of your tickets or articles, you see it here.
      </EmptyState>
    );
  }
  return (
    <>
      <NotificationRows notifications={data.items} unreadOnly={unreadOnly} />
      <Pager
        offset={offset}
        limit={NOTIFICATIONS_PER_PAGE}
        total={data.total}
        onChange={setOffset}
      />
    </>
  );
}

function Preferences() {
  const preferences = usePreferences();
  // Null when email is not set up, or cannot reach this account (slice 7.7).
  const byEmail = preferences.data?.some((item) => typeof item.email === "boolean") ?? false;
  return (
    <section aria-labelledby="preferences" className="rounded-xl border bg-card p-4">
      <h2 id="preferences" className="font-semibold">
        <T>What you are told about</T>
      </h2>
      <p className="mt-1 mb-3 text-sm text-muted-foreground">
        {byEmail
          ? "Only for you. Tick “Also by email” for what should reach you outside ExpertBridge. A change is saved at once."
          : "Only for you, and only in ExpertBridge. A change is saved at once."}
      </p>
      {preferences.isPending ? (
        <LoadingRows rows={3} />
      ) : !preferences.data ? (
        <ErrorState error={preferences.error} onRetry={() => preferences.refetch()} />
      ) : (
        <ul className="space-y-3">
          {preferences.data.map((preference) => (
            <PreferenceSwitch key={preference.key} preference={preference} />
          ))}
        </ul>
      )}
    </section>
  );
}

function PreferenceSwitch({ preference }: { preference: NotificationPreference }) {
  const save = useSavePreference();
  const { key, label, description, enabled, email } = preference;
  const id = `preference-${key}`;
  return (
    <li>
      <label className="flex cursor-pointer items-start gap-2 text-sm">
        {/* Named by its label alone; the description is read after it. */}
        <input
          type="checkbox"
          className="mt-0.5 size-4 shrink-0 accent-primary"
          checked={enabled}
          aria-labelledby={`${id}-label`}
          aria-describedby={`${id}-help`}
          onChange={(event) => save.mutate({ key, enabled: event.target.checked })}
        />
        <span className="min-w-0">
          <span id={`${id}-label`} className="font-medium">
            {label}
          </span>
          <span id={`${id}-help`} className="block text-muted-foreground">
            {description}
          </span>
        </span>
      </label>
      {typeof email === "boolean" && (
        <label className="mt-1 ml-6 flex w-fit cursor-pointer items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4 shrink-0 accent-primary"
            checked={enabled && email}
            // The email is a copy of the notification, so without one there is nothing to send.
            disabled={!enabled}
            aria-label={`Also by email: ${label}`}
            onChange={(event) => save.mutate({ key, enabled: event.target.checked, by: "email" })}
          />
          Also by email
        </label>
      )}
    </li>
  );
}

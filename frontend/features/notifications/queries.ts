import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { isAnswering } from "@/features/assistant/queries";
import { api } from "@/lib/api";
import { unlessLive } from "@/lib/live";
import { pollEvery } from "@/lib/polling";
import type {
  AppNotification,
  NotificationPage,
  NotificationPreference,
  NotificationType,
} from "@/types/api";

export const NOTIFICATIONS_PER_PAGE = 20;

const UNREAD_EVERY_MS = 15_000;
const LISTS = ["notifications", "list"];
const PREFERENCES = ["notification-preferences"];

/** The number at the bell. Asked again while the tab is in front and the user is signed in. */
export function useUnreadCount(): number | undefined {
  const { data } = useQuery({
    queryKey: ["notifications", "unread-count"],
    queryFn: () => api<{ unread: number }>("/notifications/unread-count"),
    refetchInterval: pollEvery(() => unlessLive(UNREAD_EVERY_MS)),
  });
  return data?.unread;
}

/**
 * A new notification means that something changed on a ticket or an article, so everything on the
 * page that shows them is read again. Used once, in the app shell. Returns the sentence that tells
 * people who cannot see the number at the bell. It is empty until something new arrives.
 */
export function useRefreshOnNotification(): string {
  const queryClient = useQueryClient();
  const unread = useUnreadCount();
  const [announced, setAnnounced] = useState({ unread, news: 0 });
  // Reading some clears it.
  if (unread !== announced.unread) {
    setAnnounced({ unread, news: Math.max(0, (unread ?? 0) - (announced.unread ?? unread ?? 0)) });
  }
  const before = useRef<number>(undefined);
  useEffect(() => {
    if (unread === undefined) return;
    const isNew = before.current !== undefined && unread > before.current;
    before.current = unread;
    if (!isNew) return;
    const keys = [LISTS, ["tickets"], ["articles"], ["dashboard"], ["sessions"]];
    // While an answer is being written the chat is left alone. It is read again when that ends.
    if (!isAnswering(queryClient)) keys.push(["conversations"]);
    for (const queryKey of keys) {
      // Something that is loading already, such as older messages, is not started again.
      void queryClient.invalidateQueries({ queryKey }, { cancelRefetch: false });
    }
  }, [unread, queryClient]);
  if (announced.news === 0) return "";
  // With the number at the bell, so that the sentence is never the same twice in a row.
  return `${announced.news} new ${announced.news === 1 ? "notification" : "notifications"}, ${unread} unread`;
}

type ListOptions = { unreadOnly?: boolean; offset?: number; limit?: number; enabled?: boolean };

/** Newest first. */
export function useNotifications({
  unreadOnly = false,
  offset = 0,
  limit = NOTIFICATIONS_PER_PAGE,
  enabled = true,
}: ListOptions = {}) {
  return useQuery({
    queryKey: [...LISTS, unreadOnly, limit, offset],
    queryFn: () =>
      api<NotificationPage>(
        `/notifications?unread_only=${unreadOnly}&limit=${limit}&offset=${offset}`,
      ),
    placeholderData: keepPreviousData,
    enabled,
  });
}

/** The bell, the lists and the home page all show what is unread. */
function useRefreshNotifications() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["notifications"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ]);
}

export function useMarkRead() {
  return useMutation({
    mutationFn: (id: string) =>
      api<AppNotification>(`/notifications/${id}/read`, { method: "POST" }),
    onSettled: useRefreshNotifications(),
  });
}

export function useMarkAllRead() {
  return useMutation({
    mutationFn: () => api<{ updated: number }>("/notifications/read-all", { method: "POST" }),
    onSuccess: () => toast.success("All notifications marked as read"),
    onSettled: useRefreshNotifications(),
  });
}

export function usePreferences() {
  return useQuery({
    queryKey: PREFERENCES,
    queryFn: () => api<NotificationPreference[]>("/notification-preferences"),
  });
}

type Choice = { key: NotificationType; enabled: boolean; by?: "app" | "email" };

/** Saves one switch at once. It moves immediately, and moves back when saving fails. */
export function useSavePreference() {
  const queryClient = useQueryClient();
  const show = ({ key, enabled, by = "app" }: Choice) =>
    queryClient.setQueryData<NotificationPreference[]>(PREFERENCES, (list) =>
      list?.map((item) =>
        item.key === key ? { ...item, [by === "app" ? "enabled" : "email"]: enabled } : item,
      ),
    );
  return useMutation({
    mutationKey: PREFERENCES,
    // One after the other, so that the last choice is also the last one saved.
    scope: { id: "notification-preferences" },
    mutationFn: ({ key, enabled, by = "app" }: Choice) =>
      api<NotificationPreference[]>("/notification-preferences", {
        method: "PATCH",
        body: { [by === "app" ? "preferences" : "email"]: { [key]: enabled } },
      }),
    onMutate: async (choice) => {
      await queryClient.cancelQueries({ queryKey: PREFERENCES });
      show(choice);
    },
    onSuccess: () => toast.success("Notification settings saved"),
    onError: (_error, choice) => show({ ...choice, enabled: !choice.enabled }),
    onSettled: () => {
      // Reading the list again in between would undo a switch that is still being saved.
      if (queryClient.isMutating({ mutationKey: PREFERENCES }) === 1) {
        void queryClient.invalidateQueries({ queryKey: PREFERENCES });
      }
    },
  });
}

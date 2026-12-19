import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api } from "@/lib/api";
import { unlessLive } from "@/lib/live";
import { pollEvery } from "@/lib/polling";
import type {
  MentoringSession,
  NewMentoringSession,
  Page,
  SessionAction,
  SessionChange,
} from "@/types/api";

/** Mentoring sessions (slice 7.1). */

export const SESSIONS_PER_PAGE = 20;

export type SessionList = "upcoming" | "past";

export function useSessions(when: SessionList, offset: number) {
  return useQuery({
    queryKey: ["sessions", when, offset],
    queryFn: () =>
      api<Page<MentoringSession>>(
        `/mentoring-sessions?when=${when}&limit=${SESSIONS_PER_PAGE}&offset=${offset}`,
      ),
    placeholderData: keepPreviousData,
    refetchInterval: pollEvery(() => unlessLive(60_000)),
  });
}

function useRefreshSessions() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: ["sessions"] });
}

export function useAskForSession() {
  const refresh = useRefreshSessions();
  return useMutation({
    mutationFn: (body: NewMentoringSession) =>
      api<MentoringSession>("/mentoring-sessions", { method: "POST", body }),
    meta: { showsOwnError: true },
    onSuccess: async (session) => {
      await refresh();
      toast.success(`Request sent to ${session.mentor.name}`);
    },
  });
}

const DONE: Record<SessionAction, string> = {
  accept: "Session confirmed",
  confirm: "Session confirmed",
  propose: "Proposal sent",
  decline: "Request declined",
  cancel: "Session cancelled",
  set_location: "Place saved",
};

export function useChangeSession(id: string) {
  const refresh = useRefreshSessions();
  return useMutation({
    mutationFn: (change: SessionChange) =>
      api<MentoringSession>(`/mentoring-sessions/${id}`, { method: "PATCH", body: change }),
    meta: { showsOwnError: true },
    onSuccess: (_session, { action }) => {
      toast.success(DONE[action]);
    },
    // Also after an error: the other person may have changed it meanwhile.
    onSettled: refresh,
  });
}

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api } from "@/lib/api";
import { pollEvery } from "@/lib/polling";
import type {
  AdminCategory,
  AdminTag,
  EscalationSettings,
  RoutingRule,
  TeamLeadView,
  TicketSuggestion,
} from "@/types/api";

/** Categories, tags, routing rules and escalation settings (slice 6.4). */

export function useAdminCategories() {
  return useQuery({
    queryKey: ["escalation", "categories"],
    queryFn: () => api<AdminCategory[]>("/admin/categories"),
  });
}

export function useAdminTags() {
  return useQuery({
    queryKey: ["escalation", "tags"],
    queryFn: () => api<AdminTag[]>("/admin/tags"),
  });
}

export function useEscalationSettings() {
  return useQuery({
    queryKey: ["escalation", "settings"],
    queryFn: () => api<EscalationSettings>("/admin/escalation-settings"),
  });
}

export function useRoutingRules() {
  return useQuery({
    queryKey: ["escalation", "rules"],
    queryFn: () => api<RoutingRule[]>("/routing-rules"),
  });
}

export function useTeamLead() {
  return useQuery({
    queryKey: ["escalation", "team"],
    queryFn: () => api<TeamLeadView>("/team"),
  });
}

/** Tickets that may be better off with another mentor (slice 7.4). */
export function useTicketSuggestions() {
  return useQuery({
    queryKey: ["escalation", "suggestions"],
    queryFn: () => api<TicketSuggestion[]>("/ticket-suggestions"),
    refetchInterval: pollEvery(() => 120_000),
  });
}

export function useApplySuggestion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ ticket_id, suggested_mentor }: TicketSuggestion) =>
      api<TicketSuggestion[]>(`/ticket-suggestions/${ticket_id}/apply`, {
        method: "POST",
        body: { mentor_id: suggested_mentor.id },
      }),
    meta: { showsOwnError: true },
    onSuccess: (_rest, { ticket_number, suggested_mentor }) => {
      toast.success(`${ticket_number} was given to ${suggested_mentor.name}`);
    },
    // Also after an error: the list may be out of date.
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["escalation", "suggestions"] }),
        queryClient.invalidateQueries({ queryKey: ["tickets"] }),
      ]),
  });
}

type Method = "POST" | "PUT" | "PATCH" | "DELETE";

/** A change that refreshes everything on these pages, and the ticket form's choices. */
export function useEscalationChange<T>(done: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ path, method, body }: { path: string; method: Method; body?: T }) =>
      api<unknown>(path, { method, body }),
    meta: { showsOwnError: true },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["escalation"] }),
        queryClient.invalidateQueries({ queryKey: ["tickets"] }),
      ]);
      toast.success(done);
    },
  });
}

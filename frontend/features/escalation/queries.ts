import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api } from "@/lib/api";
import type {
  AdminCategory,
  AdminTag,
  EscalationSettings,
  RoutingRule,
  TeamLeadView,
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

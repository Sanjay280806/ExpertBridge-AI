import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api } from "@/lib/api";
import type {
  AdminUser,
  AdminUserFields,
  CreatedInvitation,
  Invitation,
  InvitationFields,
  Page,
  PeopleOptions,
  Registration,
  ResetLink,
} from "@/types/api";

/** People administration (slice 6.1). Only administrators reach these endpoints. */

export const PAGE_SIZE = 20;

export type PeopleFilters = {
  q: string;
  role: string;
  team: string;
  status: string;
  offset: number;
};

export function usePeople(filters: PeopleFilters) {
  const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(filters.offset) });
  if (filters.q.trim()) params.set("q", filters.q.trim());
  if (filters.role) params.set("role", filters.role);
  if (filters.team) params.set("team_id", filters.team);
  if (filters.status) params.set("status", filters.status);
  return useQuery({
    queryKey: ["people", "list", filters],
    queryFn: () => api<Page<AdminUser>>(`/admin/users?${params}`),
    placeholderData: keepPreviousData,
  });
}

export function usePeopleOptions() {
  return useQuery({
    queryKey: ["people", "options"],
    queryFn: () => api<PeopleOptions>("/admin/users/options"),
    staleTime: 5 * 60_000,
  });
}

export function useInvitations() {
  return useQuery({
    queryKey: ["people", "invitations"],
    queryFn: () => api<Invitation[]>("/admin/invitations"),
  });
}

export function useRegistration() {
  return useQuery({
    queryKey: ["people", "registration"],
    queryFn: () => api<Registration>("/admin/registration"),
  });
}

function useRefresh() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: ["people"] });
}

export function useInvite() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (fields: InvitationFields) =>
      api<CreatedInvitation>("/admin/invitations", { method: "POST", body: fields }),
    meta: { showsOwnError: true },
    onSuccess: () => refresh(),
  });
}

export function useRevokeInvitation() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/admin/invitations/${id}`, { method: "DELETE" }),
    onSuccess: async () => {
      await refresh();
      toast.success("Invitation withdrawn. Its link no longer works.");
    },
  });
}

export function useUpdatePerson(id: string) {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (fields: AdminUserFields) =>
      api<AdminUser>(`/admin/users/${id}`, { method: "PATCH", body: fields }),
    meta: { showsOwnError: true },
    onSuccess: async () => {
      await refresh();
      toast.success("Changes saved");
    },
  });
}

export function useSetActive(id: string) {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (active: boolean) =>
      api<AdminUser>(`/admin/users/${id}/${active ? "reactivate" : "deactivate"}`, {
        method: "POST",
      }),
    meta: { showsOwnError: true },
    onSuccess: async (person) => {
      await refresh();
      toast.success(
        person.is_active
          ? `${person.name} can sign in again`
          : `${person.name} is deactivated and signed out everywhere`,
      );
    },
  });
}

export function useSetRegistration() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: Registration) =>
      api<Registration>("/admin/registration", { method: "PUT", body }),
    onSuccess: (data) => queryClient.setQueryData(["people", "registration"], data),
  });
}

/** A single-use link to choose a new password, shown once (slice 6.2, D22). */
export function useIssueResetLink(id: string) {
  return useMutation({
    mutationFn: () => api<ResetLink>(`/admin/users/${id}/reset-link`, { method: "POST" }),
    meta: { showsOwnError: true },
  });
}

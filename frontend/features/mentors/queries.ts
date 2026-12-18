import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api } from "@/lib/api";
import type {
  Availability,
  MentorFilterOptions,
  MentorFilters,
  MentorProfile,
  MentorProfileFields,
  MentorRequest,
} from "@/types/api";

/** Finding a mentor, asking them, and answering as a mentor (slice 5.8). */

export const NO_MENTOR_FILTERS: MentorFilters = {
  search: "",
  skillId: "",
  categoryId: "",
  teamId: "",
};

export const AVAILABILITY: Record<Availability, string> = {
  available: "Available",
  busy: "Busy",
  away: "Away",
};

/** The home page shows your mentor and your open request, so it is refreshed with them. */
function useRefresh() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["mentors"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      queryClient.invalidateQueries({ queryKey: ["learning"] }),
      queryClient.invalidateQueries({ queryKey: ["learning-assign"] }),
    ]);
}

export function useMentorDirectory(filters: MentorFilters) {
  const params = new URLSearchParams();
  if (filters.search.trim()) params.set("search", filters.search.trim());
  if (filters.skillId) params.set("skill_id", filters.skillId);
  if (filters.categoryId) params.set("category_id", filters.categoryId);
  if (filters.teamId) params.set("team_id", filters.teamId);
  const query = params.toString();
  return useQuery({
    queryKey: ["mentors", "directory", query],
    queryFn: () => api<MentorProfile[]>(`/mentors${query ? `?${query}` : ""}`),
    placeholderData: keepPreviousData,
  });
}

export function useMentorFilterOptions() {
  return useQuery({
    queryKey: ["mentors", "filter-options"],
    queryFn: () => api<MentorFilterOptions>("/mentors/filter-options"),
  });
}

export function useMentor(id: string) {
  return useQuery({
    queryKey: ["mentors", "one", id],
    queryFn: () => api<MentorProfile>(`/mentors/${id}`),
  });
}

export function useMyRequests(enabled = true) {
  return useQuery({
    queryKey: ["mentors", "requests", "mine"],
    queryFn: () => api<MentorRequest[]>("/mentor-requests/me"),
    enabled,
  });
}

export function useSendRequest() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (body: { mentor_id: string; message: string }) =>
      api<MentorRequest>("/mentor-requests", { method: "POST", body }),
    meta: { showsOwnError: true },
    onSuccess: async (request) => {
      await refresh();
      toast.success(`Request sent to ${request.mentor.name}`);
    },
  });
}

export function useCancelRequest() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (request: MentorRequest) =>
      api<MentorRequest>(`/mentor-requests/${request.id}`, { method: "DELETE" }),
    onSuccess: async (request) => {
      await refresh();
      toast.success(`Request to ${request.mentor.name} cancelled`);
    },
  });
}

export function useIncomingRequests() {
  return useQuery({
    queryKey: ["mentors", "requests", "incoming"],
    queryFn: () => api<MentorRequest[]>("/mentor-requests/incoming"),
  });
}

export function useAcceptRequest() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (request: MentorRequest) =>
      api<MentorRequest>(`/mentor-requests/${request.id}/accept`, { method: "POST" }),
    onSuccess: async (request) => {
      await refresh();
      toast.success(`You are now ${request.junior.name}'s mentor`);
    },
  });
}

export function useDeclineRequest() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: ({ request, reason }: { request: MentorRequest; reason: string }) =>
      api<MentorRequest>(`/mentor-requests/${request.id}/decline`, {
        method: "POST",
        body: { reason },
      }),
    meta: { showsOwnError: true },
    onSuccess: async (request) => {
      await refresh();
      toast.success(`Request from ${request.junior.name} declined`);
    },
  });
}

export function useMyMentorProfile() {
  return useQuery({
    queryKey: ["mentors", "me"],
    queryFn: () => api<MentorProfile>("/mentors/me/profile"),
  });
}

export function useSaveMentorProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (fields: MentorProfileFields) =>
      api<MentorProfile>("/mentors/me/profile", { method: "PUT", body: fields }),
    meta: { showsOwnError: true },
    onSuccess: async (profile) => {
      queryClient.setQueryData(["mentors", "me"], profile);
      await queryClient.invalidateQueries({ queryKey: ["mentors", "directory"] });
      toast.success("Your mentor profile is saved");
    },
  });
}

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api } from "@/lib/api";
import type { AssignmentFields, GivenAssignment, Learner } from "@/types/api";

/** Recommending and assigning modules (slice 5.6). Never anyone's progress. */

export function useLearners() {
  return useQuery({
    queryKey: ["learning-assign", "learners"],
    queryFn: () => api<Learner[]>("/learning/learners"),
  });
}

export function useGiven() {
  return useQuery({
    queryKey: ["learning-assign", "given"],
    queryFn: () => api<GivenAssignment[]>("/learning/assignments"),
  });
}

export function useAssign() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (fields: AssignmentFields) =>
      api<GivenAssignment>("/learning/assignments", { method: "POST", body: fields }),
    meta: { showsOwnError: true },
    onSuccess: async (item) => {
      await queryClient.invalidateQueries({ queryKey: ["learning-assign", "given"] });
      toast.success(
        `${item.kind === "assigned" ? "Assigned" : "Recommended"} ${item.module_title} to ${item.learner.name}`,
      );
    },
  });
}

export function useWithdraw() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (item: GivenAssignment) =>
      api<void>(`/learning/assignments/${item.id}`, { method: "DELETE" }),
    onSuccess: async (_, item) => {
      await queryClient.invalidateQueries({ queryKey: ["learning-assign", "given"] });
      toast.success(`Withdrawn: ${item.module_title} for ${item.learner.name}`);
    },
  });
}

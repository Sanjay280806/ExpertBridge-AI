import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api, nextOffset } from "@/lib/api";
import type { AnswerReport, NewReview, Page } from "@/types/api";

const REPORTS = ["reports"];

export function useReports(status: AnswerReport["status"]) {
  return useInfiniteQuery({
    queryKey: [...REPORTS, status],
    queryFn: ({ pageParam }) =>
      api<Page<AnswerReport>>(`/reports?limit=5&offset=${pageParam}&status=${status}`),
    initialPageParam: 0,
    getNextPageParam: nextOffset,
  });
}

/** Saves the review and closes the report. The lists are up to date before it counts as done. */
export function useReviewReport({ id, review: seen }: AnswerReport) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (review: NewReview) =>
      api<AnswerReport>(`/reports/${id}/review`, {
        method: "POST",
        body: { ...review, seen_review_id: seen?.id ?? null },
      }),
    meta: { showsOwnError: true },
    onSuccess: () => toast.success("Review saved. The employee sees it under the answer."),
    // Also after an error: another reviewer may have been faster.
    onSettled: () => queryClient.invalidateQueries({ queryKey: REPORTS }),
  });
}

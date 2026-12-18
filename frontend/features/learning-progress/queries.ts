import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api } from "@/lib/api";
import type {
  ConfidenceCheck,
  ConfidenceStage,
  ConfidenceSubject,
  LearningSettings,
  Mentee,
  ProgressEvent,
  SharedProgress,
  Sharing,
} from "@/types/api";

/** Progress over time, sharing it with a mentor, and confidence checks (slice 5.7). */

export const CONFIDENCE: Record<number, string> = {
  1: "Not confident",
  2: "A little confident",
  3: "Fairly confident",
  4: "Confident",
  5: "Very confident",
};

export function confidenceText(rating: number): string {
  return `${CONFIDENCE[rating]} (${rating})`;
}

export function useMyHistory() {
  return useQuery({
    queryKey: ["learning", "timeline"],
    queryFn: () => api<ProgressEvent[]>("/learning/progress/me/history"),
  });
}

export function useSharing() {
  return useQuery({
    queryKey: ["learning", "sharing"],
    queryFn: () => api<Sharing>("/learning/sharing"),
  });
}

export function useSetSharing() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (shared: boolean) =>
      api<Sharing>("/learning/sharing", { method: "PUT", body: { shared } }),
    onSuccess: (sharing) => {
      queryClient.setQueryData(["learning", "sharing"], sharing);
      toast.success(
        sharing.shared
          ? `${sharing.mentor?.name ?? "Your mentor"} can now see your progress`
          : "You stopped sharing your progress",
      );
    },
  });
}

export function useMentees() {
  return useQuery({
    queryKey: ["learning-assign", "mentees"],
    queryFn: () => api<Mentee[]>("/learning/mentees"),
  });
}

export function useSharedProgress(userId: string) {
  return useQuery({
    queryKey: ["learning-assign", "progress", userId],
    queryFn: () => api<SharedProgress>(`/learning/progress/${userId}`),
    retry: false,
  });
}

export function useLearningSettings() {
  return useQuery({
    queryKey: ["learning", "settings"],
    queryFn: () => api<LearningSettings>("/learning/settings"),
  });
}

export function useSetLearningSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (settings: LearningSettings) =>
      api<LearningSettings>("/learning/settings", { method: "PUT", body: settings }),
    onSuccess: (settings) => {
      queryClient.setQueryData(["learning", "settings"], settings);
      toast.success(
        settings.confidence_checks ? "Confidence checks are on" : "Confidence checks are off",
      );
    },
  });
}

export function useMyConfidence(enabled = true) {
  return useQuery({
    queryKey: ["learning", "confidence"],
    queryFn: () => api<ConfidenceCheck[]>("/confidence-checks/me"),
    enabled,
  });
}

export type ConfidenceAnswer = {
  subject_type: ConfidenceSubject;
  subject_id: string;
  stage: ConfidenceStage;
  rating: number;
};

export function useRecordConfidence() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (answer: ConfidenceAnswer) =>
      api<ConfidenceCheck>("/confidence-checks", { method: "POST", body: answer }),
    meta: { showsOwnError: true },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["learning", "confidence"] });
      toast.success("Thank you. Only you can see your answer.");
    },
  });
}

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api } from "@/lib/api";
import type {
  Difficulty,
  Interests,
  LearningModule,
  LearningModuleDetail,
  LearningPath,
  LearningProgress,
  MyAssignment,
  QuizResult,
  QuizReview,
  Recommendation,
  Skill,
  SkillRating,
} from "@/types/api";

export const LEVELS: Record<number, string> = {
  1: "New to it",
  2: "Beginner",
  3: "Working knowledge",
  4: "Confident",
  5: "Expert",
};

export function levelText(level: number | null): string {
  return level === null ? "Not rated" : `${LEVELS[level]} (${level})`;
}

/** Every page that shows learning, and the home page with its recommendations. */
function useRefreshLearning() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["learning"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ]);
}

export function useSkills() {
  return useQuery({ queryKey: ["learning", "skills"], queryFn: () => api<Skill[]>("/skills") });
}

export function useRecommendations() {
  return useQuery({
    queryKey: ["learning", "recommendations"],
    queryFn: () => api<Recommendation[]>("/learning/recommendations/me"),
  });
}

export type CatalogueFilters = { search: string; skillId: string; difficulty: "" | Difficulty };

export const NO_FILTERS: CatalogueFilters = { search: "", skillId: "", difficulty: "" };

/** Published modules. Each change of the filters asks the server; the last result stays shown. */
export function useModules(filters: CatalogueFilters = NO_FILTERS) {
  const params = new URLSearchParams();
  if (filters.search.trim()) params.set("search", filters.search.trim());
  if (filters.skillId) params.set("skill_id", filters.skillId);
  if (filters.difficulty) params.set("difficulty", filters.difficulty);
  const query = params.toString();
  return useQuery({
    queryKey: ["learning", "catalogue", query],
    queryFn: () => api<LearningModule[]>(`/learning/modules${query ? `?${query}` : ""}`),
    placeholderData: keepPreviousData,
  });
}

export function useModule(id: string) {
  return useQuery({
    queryKey: ["learning", "modules", id],
    queryFn: () => api<LearningModuleDetail>(`/learning/modules/${id}`),
  });
}

/** Published paths with your progress (slice 7.5). */
export function usePaths() {
  return useQuery({
    queryKey: ["learning", "paths"],
    queryFn: () => api<LearningPath[]>("/learning/paths"),
  });
}

/** One of your own attempts, with the answers as they were. */
export function useAttempt(id: string) {
  return useQuery({
    queryKey: ["learning", "attempts", id],
    queryFn: () => api<QuizReview>(`/learning/quiz-attempts/${id}`),
  });
}

export function useProgress() {
  return useQuery({
    queryKey: ["learning", "progress"],
    queryFn: () => api<LearningProgress>("/learning/progress/me"),
  });
}

export function useAssessSkill() {
  return useMutation({
    mutationFn: ({ skillId, level }: { skillId: string; level: number }) =>
      api<Skill>(`/users/me/skills/${skillId}`, { method: "PUT", body: { level } }),
    onSuccess: (skill) => toast.success(`${skill.name} rating saved`),
    onSettled: useRefreshLearning(),
  });
}

/** Choose a skill to develop, or stop. The recommendations change at once (slice 5.6). */
export function useSetGoal() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ skillId, on }: { skillId: string; on: boolean }) =>
      api<Skill>(`/users/me/skills/${skillId}/goal`, {
        method: "PUT",
        body: { is_learning_goal: on },
      }),
    onSuccess: (skill) => {
      // The box shows the saved choice at once, before the list is asked for again.
      queryClient.setQueryData<Skill[]>(["learning", "skills"], (skills) =>
        skills?.map((item) => (item.id === skill.id ? skill : item)),
      );
      toast.success(
        skill.is_learning_goal
          ? `${skill.name} is now a skill to develop`
          : `${skill.name} is no longer a skill to develop`,
      );
    },
    onSettled: useRefreshLearning(),
  });
}

export function useInterests() {
  return useQuery({
    queryKey: ["learning", "interests"],
    queryFn: () => api<Interests>("/users/me/interests"),
  });
}

export function useSetInterests() {
  const queryClient = useQueryClient();
  const refresh = useRefreshLearning();
  return useMutation({
    mutationFn: (categoryIds: string[]) =>
      api<Interests>("/users/me/interests", {
        method: "PUT",
        body: { category_ids: categoryIds },
      }),
    onSuccess: (interests) => {
      queryClient.setQueryData(["learning", "interests"], interests);
      toast.success("Interests saved");
    },
    onSettled: refresh,
  });
}

/** Your own ratings as you gave them, newest first. */
export function useSkillHistory() {
  return useQuery({
    queryKey: ["learning", "history"],
    queryFn: () => api<SkillRating[]>("/users/me/skill-history"),
  });
}

/** Modules a mentor or administrator recommended or assigned to you. */
export function useMyAssignments() {
  return useQuery({
    queryKey: ["learning", "assignments", "mine"],
    queryFn: () => api<MyAssignment[]>("/learning/assignments/me"),
  });
}

export function useEnroll(id: string) {
  const queryClient = useQueryClient();
  const refresh = useRefreshLearning();
  return useMutation({
    mutationFn: () =>
      api<LearningModuleDetail>(`/learning/modules/${id}/enroll`, { method: "POST" }),
    onSuccess: (module) => {
      queryClient.setQueryData(["learning", "modules", id], module);
      toast.success(`Enrolled in ${module.title}`);
    },
    onSettled: refresh,
  });
}

export function useCompleteLesson(moduleId: string) {
  const queryClient = useQueryClient();
  const refresh = useRefreshLearning();
  return useMutation({
    mutationFn: (lessonId: string) =>
      api<LearningModuleDetail>(`/learning/lessons/${lessonId}/complete`, { method: "POST" }),
    onSuccess: (module) => {
      const before = queryClient.getQueryData<LearningModuleDetail>([
        "learning",
        "modules",
        moduleId,
      ]);
      queryClient.setQueryData(["learning", "modules", moduleId], module);
      if (module.enrollment?.status === "completed" && before?.enrollment?.status !== "completed")
        toast.success(`You completed ${module.title}`);
    },
    onSettled: refresh,
  });
}

/** Answers are question ID to the chosen option, counted from 0. */
export function useSubmitQuiz(moduleId: string) {
  const queryClient = useQueryClient();
  const refresh = useRefreshLearning();
  return useMutation({
    mutationFn: (answers: Record<string, number>) =>
      api<QuizResult>(`/learning/modules/${moduleId}/quiz-attempts`, {
        method: "POST",
        body: { answers },
      }),
    onSuccess: (result) => {
      queryClient.setQueryData(["learning", "modules", moduleId], result.module);
    },
    onSettled: refresh,
  });
}

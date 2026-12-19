import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api } from "@/lib/api";
import type {
  ManagedModule,
  ManagedModuleSummary,
  ManagedPath,
  ModuleFields,
  ModuleStatus,
  PathFields,
  QuestionFields,
  Skill,
} from "@/types/api";

/** Content management for learning managers (slice 5.4). Every change returns the whole module. */

export function useManagedModules() {
  return useQuery({
    queryKey: ["learning-admin", "modules"],
    queryFn: () => api<ManagedModuleSummary[]>("/learning/manage/modules"),
  });
}

export function useManagedModule(id: string) {
  return useQuery({
    queryKey: ["learning-admin", "modules", id],
    queryFn: () => api<ManagedModule>(`/learning/manage/modules/${id}`),
  });
}

/** The catalogue, recommendations and the editor all change with the content. */
function useRefresh() {
  const queryClient = useQueryClient();
  return (module?: ManagedModule) => {
    if (module) queryClient.setQueryData(["learning-admin", "modules", module.id], module);
    return Promise.all([
      queryClient.invalidateQueries({ queryKey: ["learning-admin", "modules"], exact: true }),
      queryClient.invalidateQueries({ queryKey: ["learning"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ]);
  };
}

/** A change to one module: the result replaces the editor's copy. */
function useModuleChange<T>(request: (input: T) => Promise<ManagedModule>, done?: string) {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: request,
    meta: { showsOwnError: true },
    onSuccess: async (module) => {
      await refresh(module);
      if (done) toast.success(done);
    },
  });
}

export function useCreateModule() {
  return useModuleChange((fields: ModuleFields) =>
    api<ManagedModule>("/learning/modules", { method: "POST", body: fields }),
  );
}

export function useUpdateModule(id: string) {
  return useModuleChange(
    (changes: Partial<ModuleFields>) =>
      api<ManagedModule>(`/learning/modules/${id}`, { method: "PATCH", body: changes }),
    "Module saved",
  );
}

export const STATUS_DONE: Record<ModuleStatus, string> = {
  draft: "Moved to draft. Learners no longer find it.",
  published: "Published. Learners can now find it.",
  archived: "Archived. People already enrolled can still open it.",
};

export function useSetStatus(id: string) {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (status: ModuleStatus) =>
      api<ManagedModule>(`/learning/modules/${id}`, { method: "PATCH", body: { status } }),
    meta: { showsOwnError: true },
    onSuccess: async (module) => {
      await refresh(module);
      toast.success(STATUS_DONE[module.status]);
    },
  });
}

export type LessonFields = { title: string; content_markdown: string };

export function useAddLesson(moduleId: string) {
  return useModuleChange(
    (fields: LessonFields) =>
      api<ManagedModule>(`/learning/modules/${moduleId}/lessons`, { method: "POST", body: fields }),
    "Lesson added",
  );
}

export function useUpdateLesson() {
  return useModuleChange(
    ({ id, ...fields }: LessonFields & { id: string }) =>
      api<ManagedModule>(`/learning/lessons/${id}`, { method: "PATCH", body: fields }),
    "Lesson saved",
  );
}

export function useDeleteLesson() {
  return useModuleChange(
    (id: string) => api<ManagedModule>(`/learning/lessons/${id}`, { method: "DELETE" }),
    "Lesson deleted",
  );
}

export function useAddQuestion(moduleId: string) {
  return useModuleChange(
    (fields: QuestionFields) =>
      api<ManagedModule>(`/learning/modules/${moduleId}/questions`, {
        method: "POST",
        body: fields,
      }),
    "Question added",
  );
}

export function useUpdateQuestion() {
  return useModuleChange(
    ({ id, ...fields }: QuestionFields & { id: string }) =>
      api<ManagedModule>(`/learning/questions/${id}`, { method: "PATCH", body: fields }),
    "Question saved",
  );
}

export function useDeleteQuestion() {
  return useModuleChange(
    (id: string) => api<ManagedModule>(`/learning/questions/${id}`, { method: "DELETE" }),
    "Question deleted",
  );
}

export function useReorder(moduleId: string, kind: "lesson" | "question") {
  return useModuleChange((ids: string[]) =>
    api<ManagedModule>(`/learning/modules/${moduleId}/${kind}-order`, {
      method: "PUT",
      body: { ids },
    }),
  );
}

/** Modules to complete before this one, and paths through several modules (slice 7.5). */
export function useSetPrerequisites(moduleId: string) {
  return useModuleChange((ids: string[]) =>
    api<ManagedModule>(`/learning/modules/${moduleId}/prerequisites`, {
      method: "PUT",
      body: { ids },
    }),
  );
}

export function useManagedPaths() {
  return useQuery({
    queryKey: ["learning-admin", "paths"],
    queryFn: () => api<ManagedPath[]>("/learning/manage/paths"),
  });
}

/** Without an ID, a new path is made as a draft. */
export function useSavePath() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, fields }: { id?: string; fields: PathFields }) =>
      id
        ? api<ManagedPath>(`/learning/paths/${id}`, { method: "PATCH", body: fields })
        : api<ManagedPath>("/learning/paths", { method: "POST", body: fields }),
    meta: { showsOwnError: true },
    onSuccess: async (path) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["learning-admin", "paths"] }),
        queryClient.invalidateQueries({ queryKey: ["learning", "paths"] }),
      ]);
      toast.success(`Path “${path.title}” saved`);
    },
  });
}

export type SkillFields = { name: string; description: string; target_level: number };

export function useCreateSkill() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (fields: SkillFields) => api<Skill>("/skills", { method: "POST", body: fields }),
    meta: { showsOwnError: true },
    onSuccess: async (skill) => {
      await queryClient.invalidateQueries({ queryKey: ["learning"] });
      toast.success(`Skill “${skill.name}” added`);
    },
  });
}

export function useUpdateSkill() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...changes }: Partial<SkillFields> & { id: string }) =>
      api<Skill>(`/skills/${id}`, { method: "PATCH", body: changes }),
    meta: { showsOwnError: true },
    onSuccess: async (skill) => {
      await queryClient.invalidateQueries({ queryKey: ["learning"] });
      toast.success(`Skill “${skill.name}” saved`);
    },
  });
}

/** Moves one item up or down, and returns the new order of ids. */
export function moved(ids: string[], index: number, step: -1 | 1): string[] {
  const next = [...ids];
  const target = index + step;
  if (target < 0 || target >= next.length) return next;
  [next[index], next[target]] = [next[target], next[index]];
  return next;
}

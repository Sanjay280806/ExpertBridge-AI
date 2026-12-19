"use client";

import { CircleCheck, CircleDashed } from "lucide-react";
import Link from "next/link";

import { ErrorState } from "@/components/states";
import { Section } from "@/features/dashboard/section";
import { useT } from "@/lib/i18n";
import type { LearningPath } from "@/types/api";

import { usePaths } from "./queries";

/** Modules in a recommended order, with your progress (slice 7.5). Hidden while there are none. */
export function LearningPaths() {
  const paths = usePaths();
  if (paths.isPending || paths.data?.length === 0) return null;
  return (
    <Section
      title="Learning paths"
      description="Modules in a sensible order. A path never locks anything: start wherever you like."
    >
      {paths.isError && <ErrorState error={paths.error} onRetry={() => paths.refetch()} />}
      {paths.data && (
        <ul className="space-y-4">
          {paths.data.map((path) => (
            <PathCard key={path.id} path={path} />
          ))}
        </ul>
      )}
    </Section>
  );
}

function PathCard({ path }: { path: LearningPath }) {
  const t = useT();
  const next = path.steps.find(({ module }) => module.id === path.next_module_id);
  const titleId = `path-${path.id}`;
  return (
    <li aria-labelledby={titleId} className="rounded-xl border bg-card p-4">
      <h3 id={titleId} className="font-medium">
        {path.title}
      </h3>
      {path.description && <p className="text-sm text-muted-foreground">{path.description}</p>}
      <p className="mt-1 text-xs text-muted-foreground">
        {t("{done} of {total} modules done", {
          done: path.completed_steps,
          total: path.steps.length,
        })}
        {` · ${path.estimated_minutes} min`}
      </p>
      {path.reasons.length > 0 && next && (
        <p className="mt-2 text-sm">
          <span className="font-medium">Why: </span>
          {path.reasons.join(" ")}
        </p>
      )}
      <ol className="mt-3 space-y-1.5 text-sm">
        {path.steps.map(({ module, complete_first }) => {
          const done = module.enrollment?.status === "completed";
          const Icon = done ? CircleCheck : CircleDashed;
          return (
            <li key={module.id} className="flex items-start gap-2">
              <Icon
                aria-label={done ? "Completed" : "Not completed"}
                className={`mt-0.5 size-4 shrink-0 ${done ? "text-primary" : "text-muted-foreground"}`}
              />
              <span>
                <Link
                  href={`/learning/modules/${module.id}`}
                  className="underline-offset-4 hover:underline"
                >
                  {module.title}
                </Link>
                {!done && complete_first.length > 0 && (
                  <span className="block text-xs text-muted-foreground">
                    {t("Complete first: {titles}", { titles: complete_first.join(", ") })}
                  </span>
                )}
              </span>
            </li>
          );
        })}
      </ol>
      {next ? (
        <Link
          href={`/learning/modules/${next.module.id}`}
          className="mt-3 inline-block text-sm font-medium text-primary underline-offset-4 hover:underline"
        >
          {t("Next: {title}", { title: next.module.title })}
        </Link>
      ) : (
        <p className="mt-3 text-sm font-medium">{t("You completed this path.")}</p>
      )}
    </li>
  );
}

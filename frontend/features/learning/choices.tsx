"use client";

import { CalendarClock } from "lucide-react";
import Link from "next/link";

import { ErrorState, LoadingRows } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Section } from "@/features/dashboard/section";
import { formatDate } from "@/lib/format";
import type { MyAssignment } from "@/types/api";

import { ModuleFacts } from "./parts";
import { useInterests, useMyAssignments, useSetInterests } from "./queries";

/** Areas of interest, first chosen in the welcome steps, can be changed here (slice 5.6). */
export function InterestChoices() {
  const interests = useInterests();
  const save = useSetInterests();
  return (
    <Section
      title="Areas of interest"
      description="Skills in these areas are recommended to you before you rate them."
    >
      {interests.isPending && <LoadingRows rows={3} />}
      {interests.isError && (
        <ErrorState error={interests.error} onRetry={() => interests.refetch()} />
      )}
      {interests.data && (
        <fieldset className="rounded-xl border bg-card px-4 py-3">
          <legend className="sr-only">Areas of interest</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {interests.data.categories.map((category) => {
              // While saving, the boxes show the choice just made.
              const selected = save.isPending ? save.variables : interests.data.selected;
              const checked = selected.includes(category.id);
              return (
                <label key={category.id} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    className="size-4 accent-primary"
                    checked={checked}
                    disabled={save.isPending}
                    onChange={() =>
                      save.mutate(
                        checked
                          ? selected.filter((id) => id !== category.id)
                          : [...selected, category.id],
                      )
                    }
                  />
                  {category.name}
                </label>
              );
            })}
          </div>
        </fieldset>
      )}
    </Section>
  );
}

/** Modules a mentor or administrator recommended or assigned, with your own progress. */
export function FromMentor() {
  const assignments = useMyAssignments();
  if (assignments.isPending || !assignments.data?.length) {
    // Nothing to show until a mentor sends something; errors are shown, not hidden.
    return assignments.isError ? (
      <ErrorState error={assignments.error} onRetry={() => assignments.refetch()} />
    ) : null;
  }
  return (
    <Section
      title="From your mentor"
      count={assignments.data.length}
      description="Modules your mentor or an administrator chose for you. They cannot see your progress."
    >
      <AssignmentRows assignments={assignments.data} />
    </Section>
  );
}

export function AssignmentRows({ assignments }: { assignments: MyAssignment[] }) {
  return (
    <ul className="divide-y rounded-xl border bg-card">
      {assignments.map((item) => {
        const done = item.module.enrollment?.status === "completed";
        return (
          <li key={item.id}>
            <Link
              href={`/learning/modules/${item.module.id}`}
              className="block rounded-xl px-4 py-3 outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <span className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{item.module.title}</span>
                <Badge variant={item.kind === "assigned" ? "default" : "secondary"}>
                  {item.kind === "assigned" ? "Assigned" : "Recommended"}
                </Badge>
              </span>
              <span className="mt-0.5 block text-sm text-muted-foreground">
                {item.kind === "assigned" ? "Assigned" : "Recommended"} by{" "}
                {item.by.replace(/^Your /, "your ")}
              </span>
              {item.note && <span className="mt-1 block text-sm">“{item.note}”</span>}
              {item.due_date && !done && (
                <span className="mt-1 inline-flex items-center gap-1 text-xs text-muted-foreground">
                  <CalendarClock aria-hidden className="size-3.5" /> Due {formatDate(item.due_date)}
                </span>
              )}
              <ModuleFacts module={item.module} />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

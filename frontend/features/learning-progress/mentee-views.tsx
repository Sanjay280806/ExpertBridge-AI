"use client";

import { ArrowLeft, BookOpen, History, Lock, Users } from "lucide-react";
import Link from "next/link";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Columns, Section } from "@/features/dashboard/section";
import { ModuleFacts } from "@/features/learning/parts";
import { levelText } from "@/features/learning/queries";
import { isNotFound } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";

import { HistoryList } from "./parts";
import { useMentees, useSharedProgress } from "./queries";

/** The juniors you mentor, and whether each shares their progress with you. */
export function MenteeList() {
  const mentees = useMentees();
  // Administrators mentor nobody: the panel is left out rather than shown empty.
  if (mentees.data?.length === 0) return null;
  return (
    <Section
      title="Your mentees' progress"
      description="Each junior chooses whether to share their progress with you, and can stop at any time."
    >
      {mentees.isPending && <LoadingRows rows={2} />}
      {mentees.isError && <ErrorState error={mentees.error} onRetry={() => mentees.refetch()} />}
      {mentees.data && (
        <ul className="divide-y rounded-xl border bg-card">
          {mentees.data.map(({ learner, shared, shared_since }) => (
            <li
              key={learner.id}
              className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3"
            >
              <span>
                <span className="block font-medium">{learner.name}</span>
                <span className="text-sm text-muted-foreground">
                  {shared && shared_since
                    ? `Shared with you since ${formatDate(shared_since)}`
                    : "Not shared with you"}
                </span>
              </span>
              {shared ? (
                <Link
                  href={`/assign-learning/people/${learner.id}`}
                  aria-label={`View progress of ${learner.name}`}
                  className="text-sm font-medium text-primary underline-offset-4 hover:underline"
                >
                  View progress
                </Link>
              ) : (
                <Lock aria-hidden className="size-4 text-muted-foreground" />
              )}
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function BackLink() {
  return (
    <Link
      href="/assign-learning"
      className="mb-4 inline-flex items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
    >
      <ArrowLeft aria-hidden className="size-3.5" /> Assign learning
    </Link>
  );
}

/** A junior's progress, for their mentor, only while the junior shares it. */
export function SharedProgressView({ userId }: { userId: string }) {
  const shared = useSharedProgress(userId);
  if (shared.isPending) return <LoadingRows rows={5} />;
  if (shared.isError) {
    return isNotFound(shared.error) ? (
      <>
        <BackLink />
        <PageHeader
          title="Progress not shared"
          description="This person does not share their progress with you, or you are no longer their mentor."
        />
      </>
    ) : (
      <ErrorState error={shared.error} onRetry={() => shared.refetch()} />
    );
  }
  const { learner, shared_since, progress, history } = shared.data;
  return (
    <>
      <BackLink />
      <PageHeader
        title={`${learner.name}'s progress`}
        description={`Shared with you since ${formatDate(shared_since)}. ${learner.name} can stop sharing at any time.`}
      />
      <div className="space-y-10">
        <dl className="grid grid-cols-3 gap-3">
          {[
            ["Modules completed", progress.completed_modules],
            ["Modules in progress", progress.in_progress_modules],
            ["Lessons done", progress.completed_lessons],
          ].map(([label, value]) => (
            <div key={label} className="rounded-xl border bg-card px-4 py-3">
              <dt className="text-sm text-muted-foreground">{label}</dt>
              <dd className="text-2xl font-semibold tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
        <Columns>
          <div className="space-y-10">
            <Section title="Skills">
              <ul className="divide-y rounded-xl border bg-card">
                {progress.skills.map((skill) => (
                  <li key={skill.id} className="flex flex-wrap justify-between gap-2 px-4 py-3">
                    <span className="font-medium">
                      {skill.name}
                      {skill.is_learning_goal && (
                        <Badge variant="secondary" className="ml-2">
                          Goal
                        </Badge>
                      )}
                    </span>
                    <span className="text-sm text-muted-foreground">
                      {levelText(skill.current_level)} · target {skill.target_level}
                    </span>
                  </li>
                ))}
              </ul>
            </Section>
            <Section title="Modules">
              {progress.modules.length > 0 ? (
                <ul className="divide-y rounded-xl border bg-card">
                  {progress.modules.map((module) => (
                    <li key={module.id} className="px-4 py-3">
                      <span className="block font-medium">{module.title}</span>
                      <ModuleFacts module={module} />
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState icon={BookOpen} title="No modules yet">
                  {learner.name} has not enrolled in a module yet.
                </EmptyState>
              )}
            </Section>
            <Section title="Quiz results">
              {progress.attempts.length > 0 ? (
                <ul className="divide-y rounded-xl border bg-card">
                  {progress.attempts.map((attempt) => (
                    <li
                      key={attempt.id}
                      className="flex flex-wrap justify-between gap-2 px-4 py-3 text-sm"
                    >
                      <span>
                        <span className="font-medium">{attempt.module_title}</span>, attempt{" "}
                        {attempt.number}: {attempt.score} of {attempt.total_questions} (
                        {attempt.percent}%), {attempt.passed ? "passed" : "not passed"}
                      </span>
                      <time dateTime={attempt.attempted_at} className="text-muted-foreground">
                        {formatDateTime(attempt.attempted_at)}
                      </time>
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState icon={Users} title="No quizzes taken yet">
                  Results appear here after {learner.name}&apos;s first quiz.
                </EmptyState>
              )}
            </Section>
          </div>
          <Section title="Over time" description="Newest first.">
            {history.length > 0 ? (
              <HistoryList events={history} />
            ) : (
              <EmptyState icon={History} title="Nothing yet">
                {learner.name} has not started learning yet.
              </EmptyState>
            )}
          </Section>
        </Columns>
      </div>
    </>
  );
}

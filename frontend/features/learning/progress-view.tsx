"use client";

import { BookOpen, ClipboardCheck, History } from "lucide-react";
import Link from "next/link";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Columns, Section } from "@/features/dashboard/section";
import { MyConfidence, MyHistory, SharingCard } from "@/features/learning-progress/parts";
import { formatDateTime } from "@/lib/format";

import { AttemptRows, LearningPrivacyNote, ModuleRows } from "./parts";
import { levelText, useProgress, useSkillHistory } from "./queries";

/** Your own progress. Nobody else sees it. */
export function ProgressView() {
  const progress = useProgress();
  return (
    <>
      <PageHeader
        title="My progress"
        description="Only you can see this page, unless you share it with your mentor."
        action={
          <Button asChild variant="outline">
            <Link href="/learning">
              <BookOpen aria-hidden /> Learning
            </Link>
          </Button>
        }
      />
      {progress.isPending && <LoadingRows rows={4} />}
      {progress.isError && <ErrorState error={progress.error} onRetry={() => progress.refetch()} />}
      {progress.data && (
        <div className="space-y-10">
          <SharingCard />
          <dl className="grid grid-cols-3 gap-3">
            {[
              ["Modules completed", progress.data.completed_modules],
              ["Modules in progress", progress.data.in_progress_modules],
              ["Lessons done", progress.data.completed_lessons],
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
                  {progress.data.skills.map((skill) => (
                    <li key={skill.id} className="flex flex-wrap justify-between gap-2 px-4 py-3">
                      <span className="font-medium">{skill.name}</span>
                      <span className="text-sm text-muted-foreground">
                        {levelText(skill.current_level)} · target {skill.target_level}
                      </span>
                    </li>
                  ))}
                </ul>
              </Section>
              <RatingHistory />
              <MyConfidence />
            </div>
            <div className="space-y-10">
              <Section title="Your modules">
                {progress.data.modules.length > 0 ? (
                  <ModuleRows modules={progress.data.modules} />
                ) : (
                  <EmptyState icon={BookOpen} title="No modules yet">
                    Enrol in a module on the Learning page to see it here.
                  </EmptyState>
                )}
              </Section>
              <Section title="Quiz attempts">
                {progress.data.attempts.length > 0 ? (
                  <AttemptRows attempts={progress.data.attempts} showModule />
                ) : (
                  <EmptyState icon={ClipboardCheck} title="No quizzes taken yet">
                    Your results appear here after your first quiz.
                  </EmptyState>
                )}
              </Section>
            </div>
          </Columns>
          <MyHistory />
          <LearningPrivacyNote />
        </div>
      )}
    </>
  );
}

/** Every rating you gave, newest first (slice 5.6). */
function RatingHistory() {
  const history = useSkillHistory();
  return (
    <Section title="Your ratings over time" description="Each time you rated a skill.">
      {history.isPending && <LoadingRows rows={3} />}
      {history.isError && <ErrorState error={history.error} onRetry={() => history.refetch()} />}
      {history.data &&
        (history.data.length > 0 ? (
          <ol className="divide-y rounded-xl border bg-card">
            {history.data.map((item, index) => (
              <li
                key={`${item.skill_id}-${item.created_at}-${index}`}
                className="flex flex-wrap justify-between gap-2 px-4 py-3 text-sm"
              >
                <span>
                  <span className="font-medium">{item.skill_name}</span>: {levelText(item.level)}
                </span>
                <time dateTime={item.created_at} className="text-muted-foreground">
                  {formatDateTime(item.created_at)}
                </time>
              </li>
            ))}
          </ol>
        ) : (
          <EmptyState icon={History} title="No ratings yet">
            Rate a skill on the Learning page, and each change appears here.
          </EmptyState>
        ))}
    </Section>
  );
}

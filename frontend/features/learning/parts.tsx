"use client";

import { BookOpen, CircleCheck, CircleX, Clock, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { LearningModule, QuizAttempt, QuizQuestionResult, Recommendation } from "@/types/api";

/** Shown wherever learning is: what is used, and what never is (spec §7.11). */
export function LearningPrivacyNote() {
  return (
    <p className="flex items-start gap-2 rounded-lg border bg-muted/40 px-4 py-3 text-sm text-muted-foreground">
      <ShieldCheck aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>
        Your ratings and quiz scores are for your own learning. They are never used for employment
        decisions, and your conversations with the AI are never used to judge your skills.
      </span>
    </p>
  );
}

export function ModuleFacts({ module }: { module: LearningModule }) {
  const { enrollment } = module;
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
      <span>{module.skill_name}</span>
      <span className="capitalize">{module.difficulty}</span>
      <span className="inline-flex items-center gap-1">
        <Clock aria-hidden className="size-3" /> {module.estimated_minutes} min
      </span>
      <span>
        {module.lesson_count} {module.lesson_count === 1 ? "lesson" : "lessons"}
        {module.question_count > 0 && ` · quiz of ${module.question_count}`}
      </span>
      {enrollment?.status === "completed" && (
        <Badge variant="secondary">
          <CircleCheck aria-hidden /> Completed
        </Badge>
      )}
      {enrollment?.status === "enrolled" && (
        <Badge variant="outline">
          {enrollment.completed_lessons} of {module.lesson_count} lessons done
        </Badge>
      )}
    </span>
  );
}

export function ModuleRows({ modules }: { modules: LearningModule[] }) {
  return (
    <ul className="divide-y rounded-xl border bg-card">
      {modules.map((module) => (
        <li key={module.id}>
          <Link
            href={`/learning/modules/${module.id}`}
            className="block rounded-xl px-4 py-3 outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <span className="block font-medium">{module.title}</span>
            <ModuleFacts module={module} />
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** Each recommendation with every reason for it, so that it can be checked. */
export function RecommendationRows({ recommendations }: { recommendations: Recommendation[] }) {
  return (
    <ul className="divide-y rounded-xl border bg-card">
      {recommendations.map(({ module, reasons }) => (
        <li key={module.id} className="px-4 py-3">
          <Link
            href={`/learning/modules/${module.id}`}
            className="inline-flex items-center gap-2 font-medium text-primary underline-offset-4 hover:underline"
          >
            <BookOpen aria-hidden className="size-4" /> {module.title}
          </Link>
          <ModuleFacts module={module} />
          <p className="mt-1 text-sm">
            <span className="font-medium">Why: </span>
            {reasons.join(" ")}
          </p>
        </li>
      ))}
    </ul>
  );
}

export function AttemptRows({
  attempts,
  showModule = false,
}: {
  attempts: QuizAttempt[];
  showModule?: boolean;
}) {
  return (
    <ul className="divide-y rounded-xl border bg-card">
      {attempts.map((attempt) => (
        <li
          key={attempt.id}
          className="flex flex-wrap items-center justify-between gap-2 px-4 py-3"
        >
          <span>
            {showModule && <span className="block font-medium">{attempt.module_title}</span>}
            <span className="block text-sm">Attempt {attempt.number}</span>
            <span className="text-xs text-muted-foreground">
              {formatDateTime(attempt.attempted_at)}
            </span>
          </span>
          <span className="flex flex-wrap items-center gap-3 text-sm tabular-nums">
            {attempt.score} of {attempt.total_questions} ({attempt.percent}%)
            <Badge variant={attempt.passed ? "secondary" : "outline"}>
              {attempt.passed ? "Passed" : "Not passed"}
            </Badge>
            {attempt.can_review ? (
              <Link
                href={`/learning/attempts/${attempt.id}`}
                className="font-medium text-primary underline-offset-4 hover:underline"
                aria-label={`See answers of attempt ${attempt.number}${showModule ? ` at ${attempt.module_title}` : ""}`}
              >
                See answers
              </Link>
            ) : (
              <span className="text-xs text-muted-foreground">Answers not kept</span>
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** Each question with every option, your answer, the correct one and the explanation. */
export function QuestionResults({ results }: { results: QuizQuestionResult[] }) {
  return (
    <ol className="space-y-3">
      {results.map((item, index) => (
        <li key={item.question_id} className="rounded-xl border bg-card px-5 py-4 text-sm">
          <p className="flex items-start gap-2 font-medium">
            {item.correct ? (
              <CircleCheck aria-label="Correct" className="mt-0.5 size-4 shrink-0 text-primary" />
            ) : (
              <CircleX aria-label="Wrong" className="mt-0.5 size-4 shrink-0 text-destructive" />
            )}
            {index + 1}. {item.question}
          </p>
          <ul className="mt-2 space-y-1 pl-6">
            {item.options.map((option, choice) => {
              const chosen = item.chosen === choice;
              const right = item.correct_option === choice;
              return (
                <li
                  key={choice}
                  className={cn(
                    right && "font-medium text-emerald-700 dark:text-emerald-400",
                    chosen && !right && "text-destructive",
                    !chosen && !right && "text-muted-foreground",
                  )}
                >
                  {option}
                  {chosen && right && " (your answer, correct)"}
                  {chosen && !right && " (your answer)"}
                  {!chosen && right && " (correct answer)"}
                </li>
              );
            })}
          </ul>
          {item.chosen === null && <p className="mt-1 pl-6">You did not answer this question.</p>}
          {item.explanation && (
            <p className="mt-2 pl-6 text-muted-foreground">{item.explanation}</p>
          )}
        </li>
      ))}
    </ol>
  );
}

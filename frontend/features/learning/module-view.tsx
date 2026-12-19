"use client";

import { ArrowLeft, CircleCheck } from "lucide-react";
import Link from "next/link";
import { type FormEvent, useState } from "react";

import { Markdown } from "@/components/markdown";
import { ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Section } from "@/features/dashboard/section";
import { ConfidenceCard } from "@/features/learning-progress/parts";
import { isNotFound } from "@/lib/api";
import type { LearningModuleDetail, Lesson, QuizResult } from "@/types/api";

import { AttemptRows, LearningPrivacyNote, ModuleFacts, QuestionResults } from "./parts";
import { levelText, useCompleteLesson, useEnroll, useModule, useSubmitQuiz } from "./queries";

/** One module: enrol, read the lessons, take the quiz and see the result. */
export function ModuleView({ id }: { id: string }) {
  const query = useModule(id);
  if (query.isPending) return <LoadingRows rows={5} />;
  if (query.isError) {
    return isNotFound(query.error) ? (
      <>
        <PageHeader title="Module not found" description="It may have been taken down." />
        <BackLink />
      </>
    ) : (
      <ErrorState error={query.error} onRetry={() => query.refetch()} />
    );
  }
  const data = query.data;
  const enrolled = data.enrollment !== null;
  return (
    <>
      <BackLink />
      <PageHeader
        title={data.title}
        description={data.description}
        action={enrolled ? undefined : <EnrollButton id={id} />}
      />
      <div className="mb-8 space-y-4">
        <ModuleFacts module={data} />
        {data.enrollment?.status === "completed" && (
          <p role="status" className="flex items-center gap-2 font-medium">
            <CircleCheck aria-hidden className="size-5 text-primary" /> You completed this module.
          </p>
        )}
        {!!data.prerequisites?.length && (
          <p className="text-sm">
            <span className="font-medium">Builds on: </span>
            {data.prerequisites.map((before, index) => (
              <span key={before.id}>
                {index > 0 && ", "}
                <Link
                  href={`/learning/modules/${before.id}`}
                  className="text-primary underline-offset-4 hover:underline"
                >
                  {before.title}
                </Link>
                {before.completed && " (completed)"}
              </span>
            ))}
            {data.prerequisites.some((before) => !before.completed) &&
              ". Starting there makes this one easier, but you can begin now."}
          </p>
        )}
        {!enrolled && (
          <p className="text-sm text-muted-foreground">
            Enrol to mark lessons as done and take the quiz. You can read the lessons first.
          </p>
        )}
      </div>
      <div className="space-y-10">
        {enrolled && (
          <ConfidenceCard
            subjectType="module"
            subjectId={id}
            finished={data.enrollment?.status === "completed"}
          />
        )}
        <Section title="Lessons">
          <ol className="space-y-4">
            {data.lessons.map((lesson, index) => (
              <LessonCard
                key={lesson.id}
                lesson={lesson}
                number={index + 1}
                moduleId={id}
                enrolled={enrolled}
              />
            ))}
          </ol>
        </Section>
        {data.questions.length > 0 && <Quiz module={data} enrolled={enrolled} />}
        <LearningPrivacyNote />
      </div>
    </>
  );
}

function BackLink() {
  return (
    <Link
      href="/learning"
      className="mb-4 inline-flex items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
    >
      <ArrowLeft aria-hidden className="size-3.5" /> Learning
    </Link>
  );
}

function EnrollButton({ id }: { id: string }) {
  const enroll = useEnroll(id);
  return (
    <Button size="lg" disabled={enroll.isPending} onClick={() => enroll.mutate()}>
      {enroll.isPending ? "Enrolling…" : "Enrol"}
    </Button>
  );
}

function LessonCard({
  lesson,
  number,
  moduleId,
  enrolled,
}: {
  lesson: Lesson;
  number: number;
  moduleId: string;
  enrolled: boolean;
}) {
  const complete = useCompleteLesson(moduleId);
  const headingId = `lesson-${lesson.id}`;
  return (
    <li aria-labelledby={headingId} className="rounded-xl border bg-card px-5 py-4">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h3 id={headingId} className="font-semibold">
          {number}. {lesson.title}
        </h3>
        {lesson.completed && (
          <Badge variant="secondary">
            <CircleCheck aria-hidden /> Done
          </Badge>
        )}
      </div>
      <Markdown>{lesson.content_markdown}</Markdown>
      {enrolled && !lesson.completed && (
        <Button
          className="mt-3"
          variant="outline"
          disabled={complete.isPending}
          onClick={() => complete.mutate(lesson.id)}
        >
          Mark “{lesson.title}” as done
        </Button>
      )}
    </li>
  );
}

function Quiz({ module, enrolled }: { module: LearningModuleDetail; enrolled: boolean }) {
  const submit = useSubmitQuiz(module.id);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [result, setResult] = useState<QuizResult | null>(null);
  const unanswered = module.questions.length - Object.keys(answers).length;

  function send(event: FormEvent) {
    event.preventDefault();
    submit.mutate(answers, {
      onSuccess: (data) => {
        setResult(data);
        setAnswers({});
      },
    });
  }

  return (
    <Section
      title="Quiz"
      description={`${module.questions.length} questions. ${module.pass_percent}% or more passes. You can try again as often as you like.`}
    >
      {result ? (
        <QuizResultView result={result} onAgain={() => setResult(null)} />
      ) : (
        <form onSubmit={send} className="space-y-4">
          {module.questions.map((question, index) => (
            <fieldset key={question.id} className="rounded-xl border bg-card px-5 py-4">
              <legend className="px-1 font-medium">
                {index + 1}. {question.question}
              </legend>
              <div className="mt-2 space-y-2">
                {question.options.map((option, choice) => (
                  <label key={choice} className="flex items-start gap-2 text-sm">
                    <input
                      type="radio"
                      name={question.id}
                      className="mt-0.5"
                      checked={answers[question.id] === choice}
                      disabled={!enrolled}
                      onChange={() => setAnswers({ ...answers, [question.id]: choice })}
                    />
                    {option}
                  </label>
                ))}
              </div>
            </fieldset>
          ))}
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={!enrolled || submit.isPending}>
              {submit.isPending ? "Checking…" : "Submit answers"}
            </Button>
            <span className="text-sm text-muted-foreground">
              {enrolled
                ? unanswered > 0 &&
                  `${unanswered} not answered yet. Unanswered questions count as wrong.`
                : "Enrol to take the quiz."}
            </span>
          </div>
        </form>
      )}
      {module.attempts.length > 0 && (
        <div className="mt-6">
          <h3 className="font-medium">Your attempts</h3>
          <p className="mb-2 text-sm text-muted-foreground">
            Best score {Math.max(...module.attempts.map((a) => a.percent))}%. Every attempt is kept,
            and only you can see them.
          </p>
          <AttemptRows attempts={module.attempts} />
        </div>
      )}
    </Section>
  );
}

function QuizResultView({ result, onAgain }: { result: QuizResult; onAgain: () => void }) {
  const { attempt, results, skill } = result;
  return (
    <div className="space-y-4">
      <div role="status" className="rounded-xl border bg-card px-5 py-4">
        <p className="text-lg font-semibold">
          Attempt {attempt.number}. {attempt.passed ? "Passed" : "Not passed yet"}: {attempt.score}{" "}
          of {attempt.total_questions} ({attempt.percent}%)
        </p>
        {attempt.passed ? (
          <p className="text-sm text-muted-foreground">
            Your {skill.name} level is now {levelText(skill.current_level)}.
          </p>
        ) : (
          <p className="text-sm text-muted-foreground">
            Read the explanations below and try again.
          </p>
        )}
      </div>
      <QuestionResults results={results} />
      <Button variant="outline" onClick={onAgain}>
        Take the quiz again
      </Button>
    </div>
  );
}

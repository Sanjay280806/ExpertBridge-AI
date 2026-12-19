"use client";

import { ArrowDown, ArrowLeft, ArrowUp, Pencil, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Markdown } from "@/components/markdown";
import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Section } from "@/features/dashboard/section";
import { useSkills } from "@/features/learning/queries";
import type { ManagedLesson, ManagedModule, ManagedQuestion, ModuleStatus } from "@/types/api";

import { CorrectAnswer, DIFFICULTIES, LessonForm, ModuleForm, QuestionForm } from "./forms";
import { StatusBadge } from "./modules-admin-view";
import { Prerequisites } from "./paths-admin";
import {
  moved,
  useAddLesson,
  useAddQuestion,
  useDeleteLesson,
  useDeleteQuestion,
  useManagedModule,
  useReorder,
  useSetStatus,
  useUpdateLesson,
  useUpdateModule,
  useUpdateQuestion,
} from "./queries";

/** One module: details, publishing, lessons and quiz questions (slice 5.4). */
export function ModuleEditor({ id }: { id: string }) {
  const query = useManagedModule(id);
  const back = (
    <Button asChild variant="outline">
      <Link href="/admin/learning">
        <ArrowLeft aria-hidden /> All modules
      </Link>
    </Button>
  );
  if (query.isPending)
    return (
      <>
        <PageHeader title="Module" action={back} />
        <LoadingRows rows={6} />
      </>
    );
  if (query.isError)
    return (
      <>
        <PageHeader title="Module" action={back} />
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      </>
    );
  const data = query.data;
  return (
    <>
      <PageHeader
        title={data.title}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <StatusBadge status={data.status} />
            {data.skill_name} · {DIFFICULTIES[data.difficulty]} · {data.enrolled} enrolled,{" "}
            {data.completed} completed
          </span>
        }
        action={back}
      />
      <div className="space-y-10">
        <Publishing module={data} />
        <Details module={data} />
        <Lessons module={data} />
        <Questions module={data} />
        <Prerequisites module={data} />
      </div>
    </>
  );
}

const STATUS_HELP: Record<ModuleStatus, string> = {
  draft: "Only learning managers can see a draft.",
  published: "Learners can find, enrol in and complete this module.",
  archived:
    "Hidden from the catalogue and recommendations. People already enrolled can still open it.",
};

function Publishing({ module }: { module: ManagedModule }) {
  const setStatus = useSetStatus(module.id);
  const actions: { status: ModuleStatus; label: string }[] = [];
  if (module.status !== "published") actions.push({ status: "published", label: "Publish" });
  if (module.status !== "draft") actions.push({ status: "draft", label: "Move to draft" });
  if (module.status !== "archived") actions.push({ status: "archived", label: "Archive" });
  return (
    <Section title="Publishing" description={STATUS_HELP[module.status]}>
      <div className="space-y-3">
        {module.lessons.length === 0 && module.status !== "published" && (
          <p className="text-sm text-muted-foreground">Add at least one lesson to publish.</p>
        )}
        <div className="flex flex-wrap gap-3">
          {actions.map(({ status, label }) => (
            <Button
              key={status}
              variant={status === "published" ? "default" : "outline"}
              disabled={
                setStatus.isPending || (status === "published" && module.lessons.length === 0)
              }
              onClick={() => setStatus.mutate(status)}
            >
              {label}
            </Button>
          ))}
        </div>
        {setStatus.isError && <ErrorState error={setStatus.error} />}
      </div>
    </Section>
  );
}

function Details({ module }: { module: ManagedModule }) {
  const skills = useSkills();
  const update = useUpdateModule(module.id);
  return (
    <Section title="Details">
      <div className="rounded-xl border bg-card p-4">
        {skills.isPending && <LoadingRows rows={3} />}
        {skills.isError && <ErrorState error={skills.error} onRetry={() => skills.refetch()} />}
        {skills.data && (
          <ModuleForm
            // A new copy from the server starts the form again.
            key={module.updated_at}
            skills={skills.data}
            initial={module}
            submitLabel="Save details"
            pending={update.isPending}
            error={update.error}
            onSubmit={(fields) => update.mutate(fields)}
          />
        )}
      </div>
    </Section>
  );
}

/** Move up, move down and delete, for one item of an ordered list. */
function ItemTools({
  name,
  index,
  count,
  busy,
  onMove,
  onEdit,
  onDelete,
}: {
  name: string;
  index: number;
  count: number;
  busy: boolean;
  onMove: (step: -1 | 1) => void;
  onEdit: () => void;
  onDelete: () => void;
}) {
  return (
    <div className="flex shrink-0 gap-1">
      <Button
        variant="ghost"
        size="icon"
        disabled={busy || index === 0}
        onClick={() => onMove(-1)}
        aria-label={`Move “${name}” up`}
      >
        <ArrowUp aria-hidden />
      </Button>
      <Button
        variant="ghost"
        size="icon"
        disabled={busy || index === count - 1}
        onClick={() => onMove(1)}
        aria-label={`Move “${name}” down`}
      >
        <ArrowDown aria-hidden />
      </Button>
      <Button
        variant="ghost"
        size="icon"
        disabled={busy}
        onClick={onEdit}
        aria-label={`Edit “${name}”`}
      >
        <Pencil aria-hidden />
      </Button>
      <Button
        variant="ghost"
        size="icon"
        disabled={busy}
        onClick={onDelete}
        aria-label={`Delete “${name}”`}
      >
        <Trash2 aria-hidden />
      </Button>
    </div>
  );
}

function Lessons({ module }: { module: ManagedModule }) {
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const add = useAddLesson(module.id);
  const reorder = useReorder(module.id, "lesson");
  const remove = useDeleteLesson();
  const ids = module.lessons.map((l) => l.id);
  const busy = reorder.isPending || remove.isPending;
  return (
    <Section
      title="Lessons"
      count={module.lessons.length}
      description="Learners read them in this order. A lesson someone has completed cannot be deleted."
    >
      <div className="space-y-4">
        {module.lessons.length === 0 && !adding && (
          <EmptyState icon={Plus} title="No lessons yet">
            A module needs at least one lesson before it can be published.
          </EmptyState>
        )}
        {(reorder.isError || remove.isError) && (
          <ErrorState error={reorder.error ?? remove.error} />
        )}
        {module.lessons.length > 0 && (
          <ol className="divide-y rounded-xl border bg-card">
            {module.lessons.map((lesson, index) =>
              editing === lesson.id ? (
                <li key={lesson.id} className="p-4">
                  <EditLesson lesson={lesson} onDone={() => setEditing(null)} />
                </li>
              ) : (
                <li key={lesson.id} className="flex items-start justify-between gap-3 px-4 py-3">
                  <details className="min-w-0 flex-1">
                    <summary className="cursor-pointer font-medium">
                      {index + 1}. {lesson.title}
                    </summary>
                    <div className="mt-2 text-sm">
                      <Markdown>{lesson.content_markdown}</Markdown>
                    </div>
                  </details>
                  <ItemTools
                    name={lesson.title}
                    index={index}
                    count={ids.length}
                    busy={busy}
                    onMove={(step) => reorder.mutate(moved(ids, index, step))}
                    onEdit={() => setEditing(lesson.id)}
                    onDelete={() => {
                      if (window.confirm(`Delete the lesson “${lesson.title}”?`))
                        remove.mutate(lesson.id);
                    }}
                  />
                </li>
              ),
            )}
          </ol>
        )}
        {adding ? (
          <div className="rounded-xl border bg-card p-4">
            <LessonForm
              submitLabel="Add lesson"
              pending={add.isPending}
              error={add.error}
              onCancel={() => setAdding(false)}
              onSubmit={(fields) => add.mutate(fields, { onSuccess: () => setAdding(false) })}
            />
          </div>
        ) : (
          <Button variant="outline" onClick={() => setAdding(true)}>
            <Plus aria-hidden /> Add a lesson
          </Button>
        )}
      </div>
    </Section>
  );
}

function EditLesson({ lesson, onDone }: { lesson: ManagedLesson; onDone: () => void }) {
  const update = useUpdateLesson();
  return (
    <LessonForm
      initial={lesson}
      submitLabel="Save lesson"
      pending={update.isPending}
      error={update.error}
      onCancel={onDone}
      onSubmit={(fields) => update.mutate({ id: lesson.id, ...fields }, { onSuccess: onDone })}
    />
  );
}

function Questions({ module }: { module: ManagedModule }) {
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const add = useAddQuestion(module.id);
  const reorder = useReorder(module.id, "question");
  const remove = useDeleteQuestion();
  const ids = module.questions.map((q) => q.id);
  const busy = reorder.isPending || remove.isPending;
  return (
    <Section
      title="Quiz"
      count={module.questions.length}
      description="Optional. A learner passes with 70% or more. Answers are never sent to learners before they submit."
    >
      <div className="space-y-4">
        {(reorder.isError || remove.isError) && (
          <ErrorState error={reorder.error ?? remove.error} />
        )}
        {module.questions.length > 0 && (
          <ol className="divide-y rounded-xl border bg-card">
            {module.questions.map((question, index) =>
              editing === question.id ? (
                <li key={question.id} className="p-4">
                  <EditQuestion question={question} onDone={() => setEditing(null)} />
                </li>
              ) : (
                <li key={question.id} className="flex items-start justify-between gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">
                      {index + 1}. {question.question}
                    </p>
                    <ul className="mt-1 space-y-0.5 text-sm">
                      {question.options.map((option, i) => (
                        <li key={i}>
                          {i === question.correct_option ? (
                            <CorrectAnswer text={option} />
                          ) : (
                            <span className="text-muted-foreground">{option}</span>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                  <ItemTools
                    name={question.question}
                    index={index}
                    count={ids.length}
                    busy={busy}
                    onMove={(step) => reorder.mutate(moved(ids, index, step))}
                    onEdit={() => setEditing(question.id)}
                    onDelete={() => {
                      if (window.confirm("Delete this question? Earlier scores stay as they were."))
                        remove.mutate(question.id);
                    }}
                  />
                </li>
              ),
            )}
          </ol>
        )}
        {adding ? (
          <div className="rounded-xl border bg-card p-4">
            <QuestionForm
              submitLabel="Add question"
              pending={add.isPending}
              error={add.error}
              onCancel={() => setAdding(false)}
              onSubmit={(fields) => add.mutate(fields, { onSuccess: () => setAdding(false) })}
            />
          </div>
        ) : (
          <Button variant="outline" onClick={() => setAdding(true)}>
            <Plus aria-hidden /> Add a question
          </Button>
        )}
      </div>
    </Section>
  );
}

function EditQuestion({ question, onDone }: { question: ManagedQuestion; onDone: () => void }) {
  const update = useUpdateQuestion();
  return (
    <QuestionForm
      initial={question}
      submitLabel="Save question"
      pending={update.isPending}
      error={update.error}
      onCancel={onDone}
      onSubmit={(fields) => update.mutate({ id: question.id, ...fields }, { onSuccess: onDone })}
    />
  );
}

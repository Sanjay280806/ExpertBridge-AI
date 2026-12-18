"use client";

import { ClipboardList, Users } from "lucide-react";
import { type FormEvent, useId, useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { Columns, Section } from "@/features/dashboard/section";
import { useModules } from "@/features/learning/queries";
import { ApiError } from "@/lib/api";
import { MenteeList } from "@/features/learning-progress/mentee-views";
import { formatDate } from "@/lib/format";
import type { AssignmentKind, GivenAssignment, Learner, LearningModule } from "@/types/api";

import { useAssign, useGiven, useLearners, useWithdraw } from "./queries";

/** Mentors recommend or assign modules to juniors they mentor; administrators to anyone. */
export function AssignView() {
  const learners = useLearners();
  const modules = useModules();
  return (
    <>
      <PageHeader
        title="Assign learning"
        description="Recommend a module with a reason, or assign one to do. The person is notified. You see their progress only if they choose to share it with you."
      />
      <Columns>
        <Section title="Send a module">
          {(learners.isPending || modules.isPending) && <LoadingRows rows={4} />}
          {learners.isError && (
            <ErrorState error={learners.error} onRetry={() => learners.refetch()} />
          )}
          {modules.isError && (
            <ErrorState error={modules.error} onRetry={() => modules.refetch()} />
          )}
          {learners.data?.length === 0 && (
            <EmptyState icon={Users} title="Nobody to send learning to yet">
              You can send modules to the juniors you mentor. An administrator assigns mentors.
            </EmptyState>
          )}
          {!!learners.data?.length && modules.data && (
            <AssignForm learners={learners.data} modules={modules.data} />
          )}
        </Section>
        <Given />
      </Columns>
      <div className="mt-10">
        <MenteeList />
      </div>
    </>
  );
}

type Problems = Partial<Record<"user_id" | "module_id" | "note" | "due_date", string>>;

function AssignForm({ learners, modules }: { learners: Learner[]; modules: LearningModule[] }) {
  const id = useId();
  const assign = useAssign();
  const [userId, setUserId] = useState("");
  const [moduleId, setModuleId] = useState("");
  const [kind, setKind] = useState<AssignmentKind>("recommended");
  const [note, setNote] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [local, setLocal] = useState<Problems>({});

  const server: Problems = {};
  if (assign.error instanceof ApiError) {
    for (const { field, message } of assign.error.details) {
      if (field in { user_id: 1, module_id: 1, note: 1, due_date: 1 })
        server[field as keyof Problems] = message;
    }
  }
  const problems = { ...server, ...local };
  const otherError = !!assign.error && Object.keys(server).length === 0;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found: Problems = {};
    if (!userId) found.user_id = "Choose a person";
    if (!moduleId) found.module_id = "Choose a module";
    setLocal(found);
    if (Object.keys(found).length > 0) return;
    assign.mutate(
      {
        user_id: userId,
        module_id: moduleId,
        kind,
        note: note.trim(),
        due_date: kind === "assigned" && dueDate ? dueDate : null,
      },
      {
        onSuccess: () => {
          setModuleId("");
          setNote("");
          setDueDate("");
        },
      },
    );
  }

  return (
    <form onSubmit={submit} noValidate className="rounded-xl border bg-card p-4">
      <FieldGroup>
        {otherError && <ErrorState error={assign.error} />}
        <Field data-invalid={!!problems.user_id}>
          <FieldLabel htmlFor={`${id}-person`}>Person</FieldLabel>
          <NativeSelect
            id={`${id}-person`}
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
            aria-invalid={!!problems.user_id}
            aria-describedby={`${id}-person-error`}
          >
            <NativeSelectOption value="">Choose a person</NativeSelectOption>
            {learners.map((person) => (
              <NativeSelectOption key={person.id} value={person.id}>
                {person.name}
                {person.job_title ? `, ${person.job_title}` : ""}
                {person.team ? ` (${person.team})` : ""}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <FieldError
            id={`${id}-person-error`}
            errors={problems.user_id ? [{ message: problems.user_id }] : []}
          />
        </Field>
        <Field data-invalid={!!problems.module_id}>
          <FieldLabel htmlFor={`${id}-module`}>Module</FieldLabel>
          <NativeSelect
            id={`${id}-module`}
            value={moduleId}
            onChange={(e) => setModuleId(e.target.value)}
            aria-invalid={!!problems.module_id}
            aria-describedby={`${id}-module-error`}
          >
            <NativeSelectOption value="">Choose a module</NativeSelectOption>
            {modules.map((module) => (
              <NativeSelectOption key={module.id} value={module.id}>
                {module.title} ({module.skill_name}, {module.difficulty})
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <FieldError
            id={`${id}-module-error`}
            errors={problems.module_id ? [{ message: problems.module_id }] : []}
          />
        </Field>
        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm font-medium">How</legend>
          {(
            [
              ["recommended", "Recommend", "Shown first in their recommendations, with your name."],
              ["assigned", "Assign", "Listed as a module to do, with an optional due date."],
            ] as const
          ).map(([value, label, help]) => (
            <label key={value} className="flex items-start gap-2 text-sm">
              <input
                type="radio"
                name={`${id}-kind`}
                className="mt-0.5 size-4 accent-primary"
                checked={kind === value}
                onChange={() => setKind(value)}
              />
              <span>
                <span className="font-medium">{label}</span>
                <span className="block text-muted-foreground">{help}</span>
              </span>
            </label>
          ))}
        </fieldset>
        {kind === "assigned" && (
          <Field data-invalid={!!problems.due_date}>
            <FieldLabel htmlFor={`${id}-due`}>Due date (optional)</FieldLabel>
            <Input
              id={`${id}-due`}
              type="date"
              className="w-auto"
              value={dueDate}
              onChange={(e) => setDueDate(e.target.value)}
              aria-invalid={!!problems.due_date}
              aria-describedby={`${id}-due-error`}
            />
            <FieldError
              id={`${id}-due-error`}
              errors={problems.due_date ? [{ message: problems.due_date }] : []}
            />
          </Field>
        )}
        <Field data-invalid={!!problems.note}>
          <FieldLabel htmlFor={`${id}-note`}>Why (optional)</FieldLabel>
          <Textarea
            id={`${id}-note`}
            rows={3}
            maxLength={500}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            aria-describedby={`${id}-note-help`}
          />
          <FieldDescription id={`${id}-note-help`}>
            The person sees this with the module.
          </FieldDescription>
        </Field>
        <Button type="submit" disabled={assign.isPending} className="w-fit">
          {assign.isPending
            ? "Sending…"
            : kind === "assigned"
              ? "Assign module"
              : "Recommend module"}
        </Button>
      </FieldGroup>
    </form>
  );
}

function Given() {
  const given = useGiven();
  return (
    <Section
      title="Sent and still open"
      count={given.data?.length}
      description="Withdraw one to take it back. The person keeps any progress they made."
    >
      {given.isPending && <LoadingRows rows={3} />}
      {given.isError && <ErrorState error={given.error} onRetry={() => given.refetch()} />}
      {given.data?.length === 0 && (
        <EmptyState icon={ClipboardList} title="Nothing sent yet">
          Modules you recommend or assign appear here.
        </EmptyState>
      )}
      {!!given.data?.length && (
        <ul className="divide-y rounded-xl border bg-card">
          {given.data.map((item) => (
            <GivenRow key={item.id} item={item} />
          ))}
        </ul>
      )}
    </Section>
  );
}

function GivenRow({ item }: { item: GivenAssignment }) {
  const withdraw = useWithdraw();
  return (
    <li className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
      <div className="min-w-0">
        <p className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{item.module_title}</span>
          <Badge variant={item.kind === "assigned" ? "default" : "secondary"}>
            {item.kind === "assigned" ? "Assigned" : "Recommended"}
          </Badge>
        </p>
        <p className="text-sm text-muted-foreground">
          For {item.learner.name}
          {item.due_date && ` · due ${formatDate(item.due_date)}`}
          {item.assigned_by && ` · by ${item.assigned_by}`}
        </p>
        {item.note && <p className="mt-1 text-sm">“{item.note}”</p>}
      </div>
      <Button
        variant="outline"
        size="sm"
        disabled={withdraw.isPending}
        onClick={() => withdraw.mutate(item)}
        aria-label={`Withdraw ${item.module_title} for ${item.learner.name}`}
      >
        Withdraw
      </Button>
    </li>
  );
}

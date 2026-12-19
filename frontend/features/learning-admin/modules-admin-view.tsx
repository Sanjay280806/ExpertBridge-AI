"use client";

import { BookOpen, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useId, useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Section } from "@/features/dashboard/section";
import { LEVELS, useSkills } from "@/features/learning/queries";
import { useLearningSettings, useSetLearningSettings } from "@/features/learning-progress/queries";
import type { ModuleStatus, Skill } from "@/types/api";

import { DIFFICULTIES, ModuleForm } from "./forms";
import { PathsAdmin } from "./paths-admin";
import { useCreateModule, useCreateSkill, useManagedModules, useUpdateSkill } from "./queries";

export const STATUS_LABEL: Record<ModuleStatus, string> = {
  draft: "Draft",
  published: "Published",
  archived: "Archived",
};

export function StatusBadge({ status }: { status: ModuleStatus }) {
  const variant = status === "published" ? "default" : status === "draft" ? "secondary" : "outline";
  return <Badge variant={variant}>{STATUS_LABEL[status]}</Badge>;
}

/** Every module in any state, with counts only, and the skills they teach (slice 5.4). */
export function ModulesAdminView() {
  const [creating, setCreating] = useState(false);
  return (
    <>
      <PageHeader
        title="Learning content"
        description="Write modules, then publish them for learners. Only counts are shown here, never who is learning what."
        action={
          !creating && (
            <Button onClick={() => setCreating(true)}>
              <Plus aria-hidden /> New module
            </Button>
          )
        }
      />
      <div className="space-y-10">
        {creating && <NewModule onCancel={() => setCreating(false)} />}
        <Modules onCreate={() => setCreating(true)} />
        <PathsAdmin />
        <Skills />
        <ConfidenceSetting />
      </div>
    </>
  );
}

/** The optional before and after confidence checks (D19): off until switched on here. */
function ConfidenceSetting() {
  const settings = useLearningSettings();
  const change = useSetLearningSettings();
  return (
    <Section
      title="Confidence checks"
      description="Ask learners how confident they feel before and after a module, and before and after a resolved ticket. Answers are optional and only the learner sees them."
    >
      {settings.isPending && <LoadingRows rows={1} />}
      {settings.isError && <ErrorState error={settings.error} onRetry={() => settings.refetch()} />}
      {settings.data && (
        <label className="flex w-fit items-center gap-2 rounded-xl border bg-card px-4 py-3 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={
              change.isPending
                ? change.variables.confidence_checks
                : settings.data.confidence_checks
            }
            disabled={change.isPending}
            onChange={(event) => change.mutate({ confidence_checks: event.target.checked })}
          />
          Ask learners about their confidence
        </label>
      )}
    </Section>
  );
}

function NewModule({ onCancel }: { onCancel: () => void }) {
  const router = useRouter();
  const skills = useSkills();
  const create = useCreateModule();
  return (
    <Section
      title="New module"
      description="A new module starts as a draft. Add lessons, then publish it."
    >
      <div className="rounded-xl border bg-card p-4">
        {skills.isPending && <LoadingRows rows={3} />}
        {skills.isError && <ErrorState error={skills.error} onRetry={() => skills.refetch()} />}
        {skills.data && (
          <ModuleForm
            skills={skills.data}
            submitLabel="Create draft"
            pending={create.isPending}
            error={create.error}
            onCancel={onCancel}
            onSubmit={(fields) =>
              create.mutate(fields, {
                onSuccess: (module) => router.push(`/admin/learning/${module.id}`),
              })
            }
          />
        )}
      </div>
    </Section>
  );
}

function Modules({ onCreate }: { onCreate: () => void }) {
  const modules = useManagedModules();
  return (
    <Section title="Modules" count={modules.data?.length}>
      {modules.isPending && <LoadingRows rows={4} />}
      {modules.isError && <ErrorState error={modules.error} onRetry={() => modules.refetch()} />}
      {modules.data?.length === 0 && (
        <EmptyState
          icon={BookOpen}
          title="No modules yet"
          action={<Button onClick={onCreate}>New module</Button>}
        >
          Learners see only published modules.
        </EmptyState>
      )}
      {!!modules.data?.length && (
        <div className="rounded-xl border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Module</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Lessons</TableHead>
                <TableHead className="text-right">Questions</TableHead>
                <TableHead className="text-right">Enrolled</TableHead>
                <TableHead className="text-right">Completed</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {modules.data.map((module) => (
                <TableRow key={module.id}>
                  <TableCell className="whitespace-normal">
                    <Link
                      href={`/admin/learning/${module.id}`}
                      className="font-medium text-primary underline-offset-4 hover:underline"
                    >
                      {module.title}
                    </Link>
                    <p className="text-sm text-muted-foreground">
                      {module.skill_name} · {DIFFICULTIES[module.difficulty]}
                    </p>
                  </TableCell>
                  <TableCell>
                    <StatusBadge status={module.status} />
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{module.lesson_count}</TableCell>
                  <TableCell className="text-right tabular-nums">{module.question_count}</TableCell>
                  <TableCell className="text-right tabular-nums">{module.enrolled}</TableCell>
                  <TableCell className="text-right tabular-nums">{module.completed}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </Section>
  );
}

function Skills() {
  const skills = useSkills();
  return (
    <Section
      title="Skills"
      description="Modules teach a skill. The target is the level a new joiner should reach."
    >
      {skills.isPending && <LoadingRows rows={4} />}
      {skills.isError && <ErrorState error={skills.error} onRetry={() => skills.refetch()} />}
      {skills.data && (
        <div className="space-y-4">
          <ul className="divide-y rounded-xl border bg-card">
            {skills.data.map((skill) => (
              <SkillRow key={skill.id} skill={skill} />
            ))}
          </ul>
          <NewSkill />
        </div>
      )}
    </Section>
  );
}

function LevelSelect({
  id,
  value,
  onChange,
  disabled,
}: {
  id: string;
  value: number;
  onChange: (level: number) => void;
  disabled?: boolean;
}) {
  return (
    <NativeSelect
      id={id}
      value={String(value)}
      disabled={disabled}
      onChange={(e) => onChange(Number(e.target.value))}
    >
      {Object.entries(LEVELS).map(([level, label]) => (
        <NativeSelectOption key={level} value={level}>
          {label} ({level})
        </NativeSelectOption>
      ))}
    </NativeSelect>
  );
}

function SkillRow({ skill }: { skill: Skill }) {
  const id = useId();
  const update = useUpdateSkill();
  return (
    <li className="grid gap-2 px-4 py-3 sm:grid-cols-[minmax(0,1fr)_14rem] sm:items-center">
      <div>
        <p className="font-medium">{skill.name}</p>
        {skill.category && <p className="text-sm text-muted-foreground">{skill.category}</p>}
        {update.isError && <ErrorState error={update.error} />}
      </div>
      <div className="grid gap-1">
        <label htmlFor={id} className="text-sm text-muted-foreground">
          Target for {skill.name}
        </label>
        <LevelSelect
          id={id}
          value={skill.target_level}
          disabled={update.isPending}
          onChange={(level) => update.mutate({ id: skill.id, target_level: level })}
        />
      </div>
    </li>
  );
}

function NewSkill() {
  const id = useId();
  const create = useCreateSkill();
  const [name, setName] = useState("");
  const [target, setTarget] = useState(3);
  const [problem, setProblem] = useState("");

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) {
      setProblem("Enter the skill's name");
      return;
    }
    setProblem("");
    create.mutate(
      { name: name.trim(), description: "", target_level: target },
      { onSuccess: () => setName("") },
    );
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      className="grid gap-3 rounded-xl border bg-card p-4 sm:grid-cols-[minmax(0,1fr)_14rem_auto] sm:items-end"
    >
      <Field data-invalid={!!problem}>
        <FieldLabel htmlFor={`${id}-name`}>New skill</FieldLabel>
        <Input
          id={`${id}-name`}
          value={name}
          maxLength={100}
          onChange={(e) => setName(e.target.value)}
          aria-invalid={!!problem}
          aria-describedby={`${id}-name-error`}
        />
      </Field>
      <Field>
        <FieldLabel htmlFor={`${id}-target`}>Target level</FieldLabel>
        <LevelSelect id={`${id}-target`} value={target} onChange={setTarget} />
      </Field>
      <Button type="submit" disabled={create.isPending}>
        {create.isPending ? "Adding…" : "Add skill"}
      </Button>
      <div className="sm:col-span-3">
        <FieldError id={`${id}-name-error`} errors={problem ? [{ message: problem }] : []} />
        {create.isError && <ErrorState error={create.error} />}
      </div>
    </form>
  );
}

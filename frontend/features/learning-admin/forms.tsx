"use client";

import { CircleCheck, Plus, Trash2 } from "lucide-react";
import { type FormEvent, type ReactNode, useId, useState } from "react";

import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api";
import type { Difficulty, ModuleFields, QuestionFields, Skill } from "@/types/api";

import type { LessonFields } from "./queries";

export const DIFFICULTIES: Record<Difficulty, string> = {
  beginner: "Beginner",
  intermediate: "Intermediate",
  advanced: "Advanced",
};

type Problems = Record<string, string | undefined>;

/** Problems with one field go next to it; any other problem above the form. */
function serverProblems(error: unknown, fields: string[]): { byField: Problems; other: boolean } {
  const byField: Problems = {};
  if (!(error instanceof ApiError)) return { byField, other: !!error };
  for (const { field, message } of error.details) {
    const name = fields.find((f) => field === f || field.startsWith(`${f}.`));
    if (name) byField[name] = message;
  }
  return { byField, other: Object.keys(byField).length === 0 };
}

function Problem({ id, message }: { id: string; message?: string }) {
  return <FieldError id={id} errors={message ? [{ message }] : []} />;
}

function FormShell({
  onSubmit,
  error,
  showError,
  children,
}: {
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  error: unknown;
  showError: boolean;
  children: ReactNode;
}) {
  return (
    <form onSubmit={onSubmit} noValidate>
      <FieldGroup>
        {showError && <ErrorState error={error} />}
        {children}
      </FieldGroup>
    </form>
  );
}

// --- Module details ----------------------------------------------------------------------------

export function ModuleForm({
  skills,
  initial,
  submitLabel,
  pending,
  error,
  onSubmit,
  onCancel,
}: {
  skills: Skill[];
  initial?: ModuleFields;
  submitLabel: string;
  pending: boolean;
  error: unknown;
  onSubmit: (fields: ModuleFields) => void;
  onCancel?: () => void;
}) {
  const id = useId();
  const [title, setTitle] = useState(initial?.title ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [skillId, setSkillId] = useState(initial?.skill_id ?? "");
  const [difficulty, setDifficulty] = useState<Difficulty>(initial?.difficulty ?? "beginner");
  const [minutes, setMinutes] = useState(String(initial?.estimated_minutes ?? 30));
  const [local, setLocal] = useState<Problems>({});
  const server = serverProblems(error, [
    "title",
    "description",
    "skill_id",
    "difficulty",
    "estimated_minutes",
  ]);
  const problems = { ...server.byField, ...local };

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found: Problems = {};
    if (title.trim().length < 3) found.title = "Enter a title of at least 3 characters";
    if (!skillId) found.skill_id = "Choose the skill this module teaches";
    const count = Number(minutes);
    if (!Number.isInteger(count) || count < 1 || count > 600)
      found.estimated_minutes = "Enter a whole number of minutes from 1 to 600";
    setLocal(found);
    if (Object.keys(found).length > 0) return;
    onSubmit({
      title: title.trim(),
      description: description.trim(),
      skill_id: skillId,
      difficulty,
      estimated_minutes: count,
    });
  }

  return (
    <FormShell onSubmit={submit} error={error} showError={server.other}>
      <Field data-invalid={!!problems.title}>
        <FieldLabel htmlFor={`${id}-title`}>Title</FieldLabel>
        <Input
          id={`${id}-title`}
          value={title}
          maxLength={200}
          onChange={(e) => setTitle(e.target.value)}
          aria-invalid={!!problems.title}
          aria-describedby={`${id}-title-error`}
        />
        <Problem id={`${id}-title-error`} message={problems.title} />
      </Field>
      <Field data-invalid={!!problems.description}>
        <FieldLabel htmlFor={`${id}-description`}>Description</FieldLabel>
        <Textarea
          id={`${id}-description`}
          value={description}
          maxLength={2000}
          rows={3}
          onChange={(e) => setDescription(e.target.value)}
          aria-invalid={!!problems.description}
          aria-describedby={`${id}-description-help ${id}-description-error`}
        />
        <FieldDescription id={`${id}-description-help`}>
          Shown in the catalogue. Search looks at the title, description and skill.
        </FieldDescription>
        <Problem id={`${id}-description-error`} message={problems.description} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field data-invalid={!!problems.skill_id}>
          <FieldLabel htmlFor={`${id}-skill`}>Skill</FieldLabel>
          <NativeSelect
            id={`${id}-skill`}
            value={skillId}
            onChange={(e) => setSkillId(e.target.value)}
            aria-invalid={!!problems.skill_id}
            aria-describedby={`${id}-skill-error`}
          >
            <NativeSelectOption value="">Choose a skill</NativeSelectOption>
            {skills.map((skill) => (
              <NativeSelectOption key={skill.id} value={skill.id}>
                {skill.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <Problem id={`${id}-skill-error`} message={problems.skill_id} />
        </Field>
        <Field>
          <FieldLabel htmlFor={`${id}-level`}>Level</FieldLabel>
          <NativeSelect
            id={`${id}-level`}
            value={difficulty}
            onChange={(e) => setDifficulty(e.target.value as Difficulty)}
          >
            {Object.entries(DIFFICULTIES).map(([value, label]) => (
              <NativeSelectOption key={value} value={value}>
                {label}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field data-invalid={!!problems.estimated_minutes}>
          <FieldLabel htmlFor={`${id}-minutes`}>Minutes</FieldLabel>
          <Input
            id={`${id}-minutes`}
            type="number"
            inputMode="numeric"
            min={1}
            max={600}
            value={minutes}
            onChange={(e) => setMinutes(e.target.value)}
            aria-invalid={!!problems.estimated_minutes}
            aria-describedby={`${id}-minutes-error`}
          />
          <Problem id={`${id}-minutes-error`} message={problems.estimated_minutes} />
        </Field>
      </div>
      <div className="flex gap-3">
        <Button type="submit" disabled={pending}>
          {pending ? "Saving…" : submitLabel}
        </Button>
        {onCancel && (
          <Button type="button" variant="outline" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </FormShell>
  );
}

// --- Lesson ------------------------------------------------------------------------------------

export function LessonForm({
  initial,
  submitLabel,
  pending,
  error,
  onSubmit,
  onCancel,
}: {
  initial?: LessonFields;
  submitLabel: string;
  pending: boolean;
  error: unknown;
  onSubmit: (fields: LessonFields) => void;
  onCancel?: () => void;
}) {
  const id = useId();
  const [title, setTitle] = useState(initial?.title ?? "");
  const [content, setContent] = useState(initial?.content_markdown ?? "");
  const [local, setLocal] = useState<Problems>({});
  const server = serverProblems(error, ["title", "content_markdown"]);
  const problems = { ...server.byField, ...local };

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found: Problems = {};
    if (!title.trim()) found.title = "Enter a lesson title";
    if (!content.trim()) found.content_markdown = "Write the lesson";
    setLocal(found);
    if (Object.keys(found).length > 0) return;
    onSubmit({ title: title.trim(), content_markdown: content });
  }

  return (
    <FormShell onSubmit={submit} error={error} showError={server.other}>
      <Field data-invalid={!!problems.title}>
        <FieldLabel htmlFor={`${id}-title`}>Lesson title</FieldLabel>
        <Input
          id={`${id}-title`}
          value={title}
          maxLength={200}
          onChange={(e) => setTitle(e.target.value)}
          aria-invalid={!!problems.title}
          aria-describedby={`${id}-title-error`}
        />
        <Problem id={`${id}-title-error`} message={problems.title} />
      </Field>
      <Field data-invalid={!!problems.content_markdown}>
        <FieldLabel htmlFor={`${id}-content`}>Lesson text</FieldLabel>
        <Textarea
          id={`${id}-content`}
          value={content}
          rows={8}
          className="font-mono text-sm"
          onChange={(e) => setContent(e.target.value)}
          aria-invalid={!!problems.content_markdown}
          aria-describedby={`${id}-content-help ${id}-content-error`}
        />
        <FieldDescription id={`${id}-content-help`}>
          Markdown: headings, lists, links and code blocks are shown formatted.
        </FieldDescription>
        <Problem id={`${id}-content-error`} message={problems.content_markdown} />
      </Field>
      <div className="flex gap-3">
        <Button type="submit" disabled={pending}>
          {pending ? "Saving…" : submitLabel}
        </Button>
        {onCancel && (
          <Button type="button" variant="outline" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </FormShell>
  );
}

// --- Quiz question -----------------------------------------------------------------------------

export function QuestionForm({
  initial,
  submitLabel,
  pending,
  error,
  onSubmit,
  onCancel,
}: {
  initial?: QuestionFields;
  submitLabel: string;
  pending: boolean;
  error: unknown;
  onSubmit: (fields: QuestionFields) => void;
  onCancel?: () => void;
}) {
  const id = useId();
  const [question, setQuestion] = useState(initial?.question ?? "");
  const [options, setOptions] = useState<string[]>(initial?.options ?? ["", ""]);
  const [correct, setCorrect] = useState<number | null>(initial?.correct_option ?? null);
  const [explanation, setExplanation] = useState(initial?.explanation ?? "");
  const [local, setLocal] = useState<Problems>({});
  const server = serverProblems(error, ["question", "options", "correct_option", "explanation"]);
  const problems = { ...server.byField, ...local };

  function setOption(index: number, value: string) {
    setOptions((all) => all.map((option, i) => (i === index ? value : option)));
  }

  function removeOption(index: number) {
    setOptions((all) => all.filter((_, i) => i !== index));
    setCorrect((c) => (c === null || c === index ? null : c > index ? c - 1 : c));
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found: Problems = {};
    const cleaned = options.map((o) => o.trim());
    if (question.trim().length < 3) found.question = "Enter a question of at least 3 characters";
    if (cleaned.some((o) => !o)) found.options = "Fill in every answer, or remove the empty one";
    else if (new Set(cleaned.map((o) => o.toLowerCase())).size !== cleaned.length)
      found.options = "Each answer must be different";
    if (correct === null) found.correct_option = "Choose the correct answer";
    setLocal(found);
    if (Object.keys(found).length > 0 || correct === null) return;
    onSubmit({
      question: question.trim(),
      options: cleaned,
      correct_option: correct,
      explanation: explanation.trim(),
    });
  }

  return (
    <FormShell onSubmit={submit} error={error} showError={server.other}>
      <Field data-invalid={!!problems.question}>
        <FieldLabel htmlFor={`${id}-question`}>Question</FieldLabel>
        <Textarea
          id={`${id}-question`}
          value={question}
          rows={2}
          maxLength={1000}
          onChange={(e) => setQuestion(e.target.value)}
          aria-invalid={!!problems.question}
          aria-describedby={`${id}-question-error`}
        />
        <Problem id={`${id}-question-error`} message={problems.question} />
      </Field>
      <fieldset
        className="space-y-2"
        aria-describedby={`${id}-options-help ${id}-options-error ${id}-correct-error`}
      >
        <legend className="mb-1 text-sm font-medium">Answers</legend>
        <p id={`${id}-options-help`} className="text-sm text-muted-foreground">
          Two to six answers. Mark the correct one.
        </p>
        {options.map((option, index) => (
          <div key={index} className="flex items-center gap-2">
            <input
              type="radio"
              name={`${id}-correct`}
              className="size-4 accent-primary"
              checked={correct === index}
              onChange={() => setCorrect(index)}
              aria-label={`Answer ${index + 1} is correct`}
            />
            <Input
              value={option}
              maxLength={300}
              onChange={(e) => setOption(index, e.target.value)}
              aria-label={`Answer ${index + 1}`}
              aria-invalid={!!problems.options && !option.trim()}
            />
            <Button
              type="button"
              variant="ghost"
              size="icon"
              disabled={options.length <= 2}
              onClick={() => removeOption(index)}
              aria-label={`Remove answer ${index + 1}`}
            >
              <Trash2 aria-hidden />
            </Button>
          </div>
        ))}
        {options.length < 6 && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setOptions((all) => [...all, ""])}
          >
            <Plus aria-hidden /> Add an answer
          </Button>
        )}
        <Problem id={`${id}-options-error`} message={problems.options} />
        <Problem id={`${id}-correct-error`} message={problems.correct_option} />
      </fieldset>
      <Field>
        <FieldLabel htmlFor={`${id}-explanation`}>Explanation (optional)</FieldLabel>
        <Textarea
          id={`${id}-explanation`}
          value={explanation}
          rows={2}
          maxLength={2000}
          onChange={(e) => setExplanation(e.target.value)}
          aria-describedby={`${id}-explanation-help`}
        />
        <FieldDescription id={`${id}-explanation-help`}>
          Shown with the result, after the learner submits the quiz.
        </FieldDescription>
      </Field>
      <div className="flex gap-3">
        <Button type="submit" disabled={pending}>
          {pending ? "Saving…" : submitLabel}
        </Button>
        {onCancel && (
          <Button type="button" variant="outline" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </FormShell>
  );
}

/** The correct answer, marked for the manager. */
export function CorrectAnswer({ text }: { text: string }) {
  return (
    <span className="inline-flex items-center gap-1 font-medium text-emerald-700 dark:text-emerald-400">
      <CircleCheck aria-hidden className="size-3.5" /> {text}
      <span className="sr-only">(correct answer)</span>
    </span>
  );
}

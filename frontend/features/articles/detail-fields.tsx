"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { type Control, useController } from "react-hook-form";

import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { AccessFields } from "@/features/knowledge/access-fields";
import type { AccessOptions, Article, Category, Person } from "@/types/api";

import type { Values } from "./article-form";

type Props = { control: Control<Values>; disabled: boolean };

/** What is chosen now stays in a list, also when it is no longer offered. */
function withCurrent<T extends { id: string }>(offered: T[] = [], current: T | null): T[] {
  return current && !offered.some(({ id }) => id === current.id) ? [current, ...offered] : offered;
}

export function CategoryField({
  offered,
  current,
  ...props
}: Props & { offered: Category[] | undefined; current: Category | null }) {
  return (
    <SelectField name="category_id" label="Category (optional)" {...props}>
      <NativeSelectOption value="">No category</NativeSelectOption>
      {withCurrent(offered, current).map(({ id, name }) => (
        <NativeSelectOption key={id} value={id}>
          {name}
        </NativeSelectOption>
      ))}
    </SelectField>
  );
}

/** Looks after the article. The author does, until somebody else is chosen. */
export function OwnerField({
  offered,
  current,
  author,
  isGivenAway,
  ...props
}: Props & {
  offered: Person[] | undefined;
  current: Person | null;
  author: Person;
  /** The writer is the owner, and has chosen somebody else. */
  isGivenAway: boolean;
}) {
  const others = withCurrent(offered, current).filter(({ id }) => id !== author.id);
  return (
    <SelectField
      name="owner_user_id"
      label="Owner"
      help={
        isGivenAway
          ? "After you save this, you can no longer open the article, change it or send it for review."
          : "The owner looks after the article, and can change it and send it for review like its author. Neither of them can approve it."
      }
      {...props}
    >
      <NativeSelectOption value="">{author.name} (author)</NativeSelectOption>
      {others.map(({ id, name, job_title }) => (
        <NativeSelectOption key={id} value={id}>
          {job_title ? `${name}, ${job_title}` : name}
        </NativeSelectOption>
      ))}
    </SelectField>
  );
}

function SelectField({
  control,
  name,
  label,
  help,
  disabled,
  children,
}: Props & {
  name: "category_id" | "owner_user_id";
  label: string;
  help?: string;
  children: ReactNode;
}) {
  const { field, fieldState } = useController({ control, name });
  const id = `article-${name}`;
  return (
    <Field data-invalid={fieldState.invalid}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <NativeSelect
        id={id}
        className="w-full"
        disabled={disabled}
        aria-invalid={fieldState.invalid}
        aria-describedby={`${id}-help ${id}-error`}
        {...field}
      >
        {children}
      </NativeSelect>
      {help && <FieldDescription id={`${id}-help`}>{help}</FieldDescription>}
      <FieldError id={`${id}-error`} errors={[fieldState.error]} />
    </Field>
  );
}

export function ReadersField({
  control,
  disabled,
  options,
  hasFailed,
  people,
}: Props & {
  options: AccessOptions | undefined;
  hasFailed: boolean;
  /** How many single people can read it as well. They can only be chosen in the database. */
  people: number;
}) {
  const {
    field: { value, onChange, ref },
    fieldState,
  } = useController({ control, name: "access" });
  return (
    <fieldset disabled={disabled} className="flex min-w-0 flex-col gap-5">
      <AccessFields
        id="article-access"
        label="Who can read it"
        note="Its author, its owner and reviewers can open it as well."
        ref={ref}
        value={value}
        onChange={onChange}
        problem={fieldState.error?.message}
        options={options}
        hasFailed={hasFailed}
      />
      {people > 0 && (
        <p className="text-sm text-muted-foreground">
          Also shared with {people} single {people === 1 ? "person" : "people"}. Choosing other
          teams or roles removes that.
        </p>
      )}
    </fieldset>
  );
}

/** Where the article comes from. Nobody can change this. */
export function Origin({ author, ticket }: { author: Person; ticket: Article["source_ticket"] }) {
  return (
    <dl className="grid gap-4 text-sm sm:grid-cols-2">
      <div>
        <dt className="mb-0.5 text-xs text-muted-foreground">Author</dt>
        <dd className="wrap-break-word">{author.name}</dd>
      </div>
      {ticket && (
        <div>
          <dt className="mb-0.5 text-xs text-muted-foreground">Written from</dt>
          <dd>
            {/* A new tab, because this one holds the text. */}
            <Link
              href={`/tickets/${ticket.id}`}
              target="_blank"
              className="font-medium text-primary underline underline-offset-3"
            >
              Ticket {ticket.ticket_number} <span className="sr-only">(in a new tab)</span>
            </Link>
          </dd>
        </div>
      )}
    </dl>
  );
}

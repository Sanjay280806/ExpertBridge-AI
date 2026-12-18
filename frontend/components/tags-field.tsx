import type { ComponentProps } from "react";

import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { MAX_TAGS } from "@/lib/tags";

type Props = ComponentProps<typeof Input> & { id: string; error?: { message?: string } };

/** The same field for tickets and articles. Check it with `tagsText`, read it with `splitTags`. */
export function TagsField({ id, error, ...input }: Props) {
  return (
    <Field data-invalid={!!error}>
      <FieldLabel htmlFor={id}>Tags (optional)</FieldLabel>
      <Input
        id={id}
        placeholder="docker, migrations"
        aria-invalid={!!error}
        aria-describedby={`${id}-help ${id}-error`}
        {...input}
      />
      <FieldDescription id={`${id}-help`}>
        Up to {MAX_TAGS} words, separated by commas.
      </FieldDescription>
      <FieldError id={`${id}-error`} errors={[error]} />
    </Field>
  );
}

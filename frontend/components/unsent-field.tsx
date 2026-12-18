import type { ReactNode } from "react";

import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";

/** Text that can no longer be sent, so that it can still be copied. */
export function UnsentField({
  label,
  text,
  children,
}: {
  label: string;
  text: string;
  children: ReactNode;
}) {
  const id = `unsent-${label.toLowerCase().replaceAll(/[^a-z]+/g, "-")}`;
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Textarea
        id={id}
        rows={4}
        className="max-h-60"
        readOnly
        value={text}
        aria-describedby={`${id}-help`}
      />
      <FieldDescription id={`${id}-help`} role="alert">
        {children}
      </FieldDescription>
    </Field>
  );
}

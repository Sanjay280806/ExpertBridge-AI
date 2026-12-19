"use client";

import { Field, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useT } from "@/lib/i18n";

const LENGTHS = [15, 30, 45, 60, 90, 120];

export function StartField({
  id,
  label,
  value,
  invalid,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  invalid?: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <Field data-invalid={invalid || undefined}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Input
        id={id}
        type="datetime-local"
        value={value}
        aria-invalid={invalid || undefined}
        onChange={(event) => onChange(event.target.value)}
      />
    </Field>
  );
}

export function LengthField({
  id,
  minutes,
  onChange,
}: {
  id: string;
  minutes: number;
  onChange: (minutes: number) => void;
}) {
  const t = useT();
  return (
    <Field>
      <FieldLabel htmlFor={id}>{t("Length")}</FieldLabel>
      <NativeSelect
        id={id}
        value={String(minutes)}
        onChange={(event) => onChange(Number(event.target.value))}
      >
        {LENGTHS.map((count) => (
          <NativeSelectOption key={count} value={count}>
            {t("{count} minutes", { count })}
          </NativeSelectOption>
        ))}
      </NativeSelect>
    </Field>
  );
}

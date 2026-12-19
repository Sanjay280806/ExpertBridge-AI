"use client";

import { useId } from "react";

import { ErrorState } from "@/components/states";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Section } from "@/features/dashboard/section";
import { LANGUAGES, useT } from "@/lib/i18n";
import { deviceTimeZone, timeZones } from "@/lib/time-zones";
import type { AnswerLanguage, Language, Me } from "@/types/api";

import { useUpdateProfile } from "./queries";

/** Saved with each choice (slices 7.1 and 7.6). */
export function LanguageAndTime({ user }: { user: Me }) {
  const t = useT();
  const id = useId();
  const save = useUpdateProfile();
  return (
    <Section title="Language and time">
      <div className="space-y-4 rounded-xl border bg-card p-4">
        {save.error && <ErrorState error={save.error} />}
        <Field>
          <FieldLabel htmlFor={`${id}-language`}>{t("Language of the interface")}</FieldLabel>
          <NativeSelect
            id={`${id}-language`}
            value={user.language ?? "en"}
            disabled={save.isPending}
            aria-describedby={`${id}-language-help`}
            onChange={(event) => save.mutate({ language: event.target.value as Language })}
          >
            {Object.entries(LANGUAGES).map(([code, name]) => (
              <NativeSelectOption key={code} value={code} lang={code}>
                {name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <FieldDescription id={`${id}-language-help`}>
            {t("Some parts of the application are still in English.")}
          </FieldDescription>
        </Field>
        <Field>
          <FieldLabel htmlFor={`${id}-answers`}>{t("Language of AI answers")}</FieldLabel>
          <NativeSelect
            id={`${id}-answers`}
            value={user.answer_language ?? "auto"}
            disabled={save.isPending}
            aria-describedby={`${id}-answers-help`}
            onChange={(event) =>
              save.mutate({ answer_language: event.target.value as AnswerLanguage })
            }
          >
            <NativeSelectOption value="auto">{t("Same as my question")}</NativeSelectOption>
            {Object.entries(LANGUAGES).map(([code, name]) => (
              <NativeSelectOption key={code} value={code} lang={code}>
                {name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <FieldDescription id={`${id}-answers-help`}>
            {t(
              "Company documents stay in their own language, and commands and names are not translated.",
            )}
          </FieldDescription>
        </Field>
        <Field>
          <FieldLabel htmlFor={`${id}-zone`}>{t("Time zone")}</FieldLabel>
          <NativeSelect
            id={`${id}-zone`}
            value={user.time_zone ?? ""}
            disabled={save.isPending}
            aria-describedby={`${id}-zone-help`}
            onChange={(event) => save.mutate({ time_zone: event.target.value || null })}
          >
            <NativeSelectOption value="">
              {t("Same as this device ({zone})", { zone: deviceTimeZone() })}
            </NativeSelectOption>
            {timeZones(user.time_zone ? [user.time_zone] : []).map((zone) => (
              <NativeSelectOption key={zone} value={zone}>
                {zone.replaceAll("_", " ")}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <FieldDescription id={`${id}-zone-help`}>
            {t("Times of mentoring sessions are shown in it.")}
          </FieldDescription>
        </Field>
      </div>
    </Section>
  );
}

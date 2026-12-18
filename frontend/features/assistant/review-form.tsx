"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import type { ReactNode } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";
import type { NewReview, Review, ReviewVerdict } from "@/types/api";

import { VERDICTS } from "./human-review";

const VERDICT_KEYS = Object.keys(VERDICTS) as [ReviewVerdict, ...ReviewVerdict[]];
// The same rules as the API (decision D1): a correction for these, an explanation unless correct.
const NEEDS_CORRECTION: ReviewVerdict[] = ["partially_correct", "incorrect"];
const MAX_CORRECTION = 8000;
const MAX_EXPLANATION = 4000;

const reviewSchema = z
  .object({
    verdict: z.enum(VERDICT_KEYS, { error: "Choose a verdict" }),
    // Its length is checked below, only when it is sent: "Correct" hides the field but keeps its
    // text, and a hidden error would stop the save without a message.
    corrected_answer: z.string().trim(),
    explanation: z
      .string()
      .trim()
      .max(MAX_EXPLANATION, `Keep the explanation under ${MAX_EXPLANATION} characters`),
    suitable_for_reuse: z.boolean(),
  })
  .superRefine((values, context) => {
    if (values.verdict !== "correct" && values.corrected_answer.length > MAX_CORRECTION) {
      context.addIssue({
        code: "custom",
        path: ["corrected_answer"],
        message: `Keep the corrected answer under ${MAX_CORRECTION} characters`,
      });
    }
    if (NEEDS_CORRECTION.includes(values.verdict) && !values.corrected_answer) {
      context.addIssue({
        code: "custom",
        path: ["corrected_answer"],
        message: "Write the corrected answer",
      });
    }
    if (values.verdict !== "correct" && !values.explanation) {
      context.addIssue({
        code: "custom",
        path: ["explanation"],
        message: "Say what was missing or wrong",
      });
    }
  });

type ReviewValues = z.infer<typeof reviewSchema>;

type Props = {
  /** Starts the IDs of the fields, so it is different for each form on a page. */
  id: string;
  /** Reviewing again starts from this review, which stays saved as it was. */
  latest?: Review | null;
  /** Who sees the review, as the start of a sentence. */
  asker: string;
  /** Fails when it is not saved. The form shows `error` and keeps the text. */
  onSave: (review: NewReview) => Promise<unknown>;
  isSaving: boolean;
  error: unknown;
  onDone: () => void;
  onCancel: () => void;
  /** Shown above the buttons. */
  note?: ReactNode;
};

/**
 * A verdict on an AI answer (spec section 7.8, decision D1), by the mentor of a ticket or by a
 * reviewer of reported answers. Each review is saved as a new record.
 */
export function ReviewForm({
  id: prefix,
  latest,
  asker,
  onSave,
  isSaving,
  error,
  onDone,
  onCancel,
  note,
}: Props) {
  // A first review starts without a verdict, so that the reviewer chooses one on purpose.
  const form = useForm<ReviewValues, unknown, ReviewValues>({
    resolver: zodResolver(reviewSchema),
    defaultValues: {
      verdict: latest?.verdict,
      corrected_answer: latest?.corrected_answer ?? "",
      explanation: latest?.explanation ?? "",
      suitable_for_reuse: latest?.suitable_for_reuse ?? false,
    },
  });
  const verdict = useWatch({ control: form.control, name: "verdict" });
  const errors = form.formState.errors;
  const id = (name: string) => `${prefix}-${name}`;
  const needsCorrection = verdict !== undefined && NEEDS_CORRECTION.includes(verdict);

  return (
    <form
      noValidate
      aria-label="Your review"
      onSubmit={form.handleSubmit(async (values) => {
        try {
          await onSave({
            verdict: values.verdict,
            // A correct answer needs no correction, so the label stays "Human-reviewed".
            corrected_answer: values.verdict === "correct" ? null : values.corrected_answer || null,
            explanation: values.explanation || null,
            suitable_for_reuse: values.suitable_for_reuse,
          });
        } catch {
          return; // Shown below.
        }
        onDone();
      })}
    >
      <FieldGroup className="gap-4">
        <fieldset aria-describedby={id("verdict-error")}>
          <legend className="mb-2 text-sm font-medium">Verdict on the AI answer</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {VERDICT_KEYS.map((key) => (
              <label
                key={key}
                className="flex cursor-pointer items-start gap-2 rounded-lg border p-3 text-sm has-checked:border-primary has-checked:bg-primary/5 has-focus-visible:ring-[3px] has-focus-visible:ring-ring/50"
              >
                {/* Named by the verdict alone; its description is read after it. */}
                <input
                  type="radio"
                  value={key}
                  className="mt-0.5 size-4 shrink-0 accent-primary"
                  aria-labelledby={id(`${key}-label`)}
                  aria-describedby={id(`${key}-help`)}
                  {...form.register("verdict")}
                />
                <span className="min-w-0">
                  <span id={id(`${key}-label`)} className="font-medium">
                    {VERDICTS[key].label}
                  </span>
                  <span id={id(`${key}-help`)} className="block text-muted-foreground">
                    {VERDICTS[key].description}
                  </span>
                </span>
              </label>
            ))}
          </div>
          <FieldError id={id("verdict-error")} errors={[errors.verdict]} />
        </fieldset>

        {verdict === "correct" ? (
          <p className="text-sm text-muted-foreground">
            A correct answer needs no corrected answer.
          </p>
        ) : (
          <Field data-invalid={!!errors.corrected_answer}>
            <FieldLabel htmlFor={id("corrected")}>Corrected answer</FieldLabel>
            <Textarea
              id={id("corrected")}
              rows={6}
              className="max-h-96"
              readOnly={isSaving}
              aria-invalid={!!errors.corrected_answer}
              aria-describedby={`${id("corrected-help")} ${id("corrected-error")}`}
              {...form.register("corrected_answer")}
            />
            <FieldDescription id={id("corrected-help")}>
              {needsCorrection ? "Required for this verdict." : "Optional for this verdict."}{" "}
              {asker} sees it under the original answer. Markdown and code blocks supported.
            </FieldDescription>
            <FieldError id={id("corrected-error")} errors={[errors.corrected_answer]} />
          </Field>
        )}

        <Field data-invalid={!!errors.explanation}>
          <FieldLabel htmlFor={id("explanation")}>What was missing or wrong</FieldLabel>
          <Textarea
            id={id("explanation")}
            rows={4}
            className="max-h-72"
            readOnly={isSaving}
            aria-invalid={!!errors.explanation}
            aria-describedby={`${id("explanation-help")} ${id("explanation-error")}`}
            {...form.register("explanation")}
          />
          <FieldDescription id={id("explanation-help")}>
            {verdict === "correct"
              ? "Optional for a correct answer."
              : "Required unless the answer is correct."}
          </FieldDescription>
          <FieldError id={id("explanation-error")} errors={[errors.explanation]} />
        </Field>

        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-0.5 size-4 shrink-0 accent-primary"
            aria-labelledby={id("reuse-label")}
            aria-describedby={id("reuse-help")}
            {...form.register("suitable_for_reuse")}
          />
          <span>
            <span id={id("reuse-label")} className="font-medium">
              Suitable for reuse
            </span>
            <span id={id("reuse-help")} className="block text-muted-foreground">
              The question and the right answer would help other employees. This is only noted;
              nothing is published.
            </span>
          </span>
        </label>

        {error ? <ErrorState error={error} /> : null}
        {note}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="outline" onClick={onCancel}>
            Cancel
          </Button>
          <Button type="submit" disabled={isSaving}>
            {isSaving ? "Saving…" : "Save review"}
          </Button>
        </div>
      </FieldGroup>
    </form>
  );
}

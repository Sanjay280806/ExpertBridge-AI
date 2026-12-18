"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Bot, CircleCheck, ClipboardCheck } from "lucide-react";
import { useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { Markdown } from "@/components/markdown";
import { ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";
import { VERDICTS } from "@/features/assistant/human-review";
import type { AnswerReview, ReviewVerdict, SharedAnswer, Ticket } from "@/types/api";

import { useReviewAnswer } from "./queries";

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
  ticket: Ticket;
  messageId: string;
  answer: SharedAnswer;
  /** The latest review of this answer on this ticket, if there is one. */
  latest?: AnswerReview;
};

/**
 * For the assigned mentor (spec section 7.8): the AI answer and its sources beside the
 * resolution, and a verdict on the answer. Each review is saved as a new record, so the mentor can
 * review again; the AI answer itself never changes.
 */
export function ReviewPanel({ ticket, messageId, answer, latest }: Props) {
  const [open, setOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const titleId = `review-${messageId}`;
  const formId = `review-form-${messageId}`;
  const close = () => {
    setOpen(false);
    // The form disappears, so keyboard users continue from the button that opened it.
    toggle.current?.focus({ preventScroll: true });
  };
  return (
    <section
      aria-labelledby={titleId}
      className="rounded-xl border border-dashed border-foreground/25 bg-card p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h3 id={titleId} className="flex items-center gap-1.5 font-semibold">
            <ClipboardCheck aria-hidden className="size-4" /> Review the AI answer
          </h3>
          <p className="text-sm text-muted-foreground">
            {latest
              ? "You can review it again. Every review is kept, and the latest one counts."
              : `Compare it with the resolution. ${ticket.created_by.name} sees your review under the original answer, which never changes.`}
          </p>
        </div>
        <Button
          ref={toggle}
          variant="outline"
          aria-expanded={open}
          aria-controls={open ? formId : undefined}
          onClick={() => (open ? close() : setOpen(true))}
        >
          {open ? "Close review" : latest ? "Review again" : "Start review"}
        </Button>
      </div>
      {open && (
        <div id={formId} className="mt-4 space-y-4">
          <Comparison ticket={ticket} answer={answer} />
          <ReviewForm
            ticket={ticket}
            messageId={messageId}
            latest={latest}
            onDone={close}
            onCancel={close}
          />
        </div>
      )}
    </section>
  );
}

/** Side by side on wide screens, one above the other on phones. */
function Comparison({ ticket, answer }: { ticket: Ticket; answer: SharedAnswer }) {
  const finished = ticket.status === "resolved" || ticket.status === "closed";
  return (
    <div className="grid gap-3 md:grid-cols-2">
      <section
        aria-label="AI answer and its sources"
        className="min-w-0 rounded-lg border border-ai/20 bg-ai-soft p-3"
      >
        <h4 className="flex items-center gap-1.5 text-sm font-semibold text-ai">
          <Bot aria-hidden className="size-4" /> AI answer
        </h4>
        <div className="mt-1">
          <Markdown>{answer.content}</Markdown>
        </div>
        <h5 className="mt-3 text-sm font-semibold">Sources</h5>
        {answer.sources.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            None: no approved company document was used for this answer.
          </p>
        ) : (
          <ol className="mt-1 space-y-2">
            {answer.sources.map((source) => (
              <li key={source.citation_number} className="rounded-md border bg-card p-2 text-sm">
                <p className="font-medium wrap-break-word">
                  <span className="mr-1.5 text-ai tabular-nums">{source.citation_number}</span>
                  {source.source_title}
                  {source.page_or_section && (
                    <span className="text-muted-foreground"> · {source.page_or_section}</span>
                  )}
                </p>
                {/* Word for word, as in the source panel: Markdown could change commands. */}
                <p className="mt-1 wrap-break-word whitespace-pre-wrap text-muted-foreground">
                  {source.excerpt}
                </p>
              </li>
            ))}
          </ol>
        )}
      </section>
      <section
        aria-label="The resolution"
        className="min-w-0 rounded-lg border border-success/25 bg-success-soft p-3"
      >
        <h4 className="flex items-center gap-1.5 text-sm font-semibold text-success">
          <CircleCheck aria-hidden className="size-4" /> Resolution
        </h4>
        {ticket.resolution_summary ? (
          <>
            {!finished && (
              <p className="text-xs text-muted-foreground">From before the ticket was reopened.</p>
            )}
            <div className="mt-1">
              <Markdown keepLines>{ticket.resolution_summary}</Markdown>
            </div>
          </>
        ) : (
          <p className="mt-1 text-sm text-muted-foreground">
            Not resolved yet: you can review now or after resolving.
          </p>
        )}
      </section>
    </div>
  );
}

type FormProps = {
  ticket: Ticket;
  messageId: string;
  latest?: AnswerReview;
  onDone: () => void;
  onCancel: () => void;
};

function ReviewForm({ ticket, messageId, latest, onDone, onCancel }: FormProps) {
  const review = useReviewAnswer(ticket.id);
  // Reviewing again starts from the latest review, which stays saved as it was. A first review
  // starts without a verdict, so the mentor chooses one on purpose.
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
  const id = (name: string) => `${messageId}-${name}`;
  const needsCorrection = verdict !== undefined && NEEDS_CORRECTION.includes(verdict);
  const asker = ticket.created_by.name;

  return (
    <form
      noValidate
      aria-label="Your review"
      onSubmit={form.handleSubmit(async (values) => {
        const saved = await review
          .mutateAsync({
            messageId,
            verdict: values.verdict,
            // A correct answer needs no correction, so the label stays "Human-reviewed".
            corrected_answer: values.verdict === "correct" ? null : values.corrected_answer || null,
            explanation: values.explanation || null,
            suitable_for_reuse: values.suitable_for_reuse,
          })
          .catch(() => null); // Shown below.
        if (saved) onDone();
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
              readOnly={review.isPending}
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
            readOnly={review.isPending}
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

        {/* Knowledge articles arrive in Phase 4, so this is labelled instead of a dead button. */}
        <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          <Badge variant="outline">Planned</Badge> Propose a knowledge article from this answer.
        </p>

        {review.error ? <ErrorState error={review.error} /> : null}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="outline" onClick={onCancel}>
            Cancel
          </Button>
          <Button type="submit" disabled={review.isPending}>
            {review.isPending ? "Saving…" : "Save review"}
          </Button>
        </div>
      </FieldGroup>
    </form>
  );
}

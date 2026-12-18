"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Flag, ThumbsDown, ThumbsUp } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import type { Article, ArticleFeedback, ArticleProblem } from "@/types/api";

import { useRateArticle, useReportArticle } from "./queries";
import { PROBLEMS } from "./shared";

/** For readers of an approved article, not for the people who wrote it. */
export function ReaderFeedback({ article }: { article: Article }) {
  const { allowed_actions, own_flag } = article;
  if (!allowed_actions.includes("rate")) return null;
  return (
    <section
      aria-labelledby="article-feedback"
      className="space-y-3 rounded-xl border bg-card p-4 text-sm"
    >
      {/* Another article, or a new version, starts with an empty form. */}
      <Rating key={`${article.id} ${article.version}`} article={article} />
      {allowed_actions.includes("flag") && <ReportDialog article={article} />}
      {own_flag && (
        <p
          id={REPORTED_ID}
          tabIndex={-1}
          className="flex items-start gap-1.5 rounded-sm text-muted-foreground outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <Flag aria-hidden className="mt-0.5 size-3.5 shrink-0" />
          <span>
            You reported this article as {PROBLEMS[own_flag.reason].label.toLowerCase()}. Its owner
            and the reviewers can see your report, but not your name.
          </span>
        </p>
      )}
    </section>
  );
}

function Rating({ article }: { article: Article }) {
  const rate = useRateArticle(article.id);
  const [comment, setComment] = useState("");
  const { own_feedback } = article;
  // Choosing the same again changes nothing, and so never removes a saved comment.
  function choose(helpful: boolean) {
    if (own_feedback?.helpful !== helpful) rate.mutate({ helpful, comment: null });
  }
  return (
    <>
      <h2 id="article-feedback" className="font-semibold">
        Did this article help you?
      </h2>
      <div role="group" aria-labelledby="article-feedback" className="flex flex-wrap gap-2">
        <Button
          variant="outline"
          size="sm"
          aria-pressed={own_feedback?.helpful === true}
          disabled={rate.isPending}
          className={cn(own_feedback?.helpful && "bg-success-soft text-success")}
          onClick={() => choose(true)}
        >
          <ThumbsUp aria-hidden /> Helpful
        </Button>
        <Button
          variant="outline"
          size="sm"
          aria-pressed={own_feedback?.helpful === false}
          disabled={rate.isPending}
          className={cn(own_feedback?.helpful === false && "bg-warning-soft text-warning")}
          onClick={() => choose(false)}
        >
          <ThumbsDown aria-hidden /> Not helpful
        </Button>
      </div>
      {own_feedback?.helpful === false && (
        <WhatIsMissing
          saved={own_feedback}
          comment={comment}
          onComment={setComment}
          isPending={rate.isPending}
          onSave={() => rate.mutate({ helpful: false, comment: comment.trim() })}
        />
      )}
      {rate.error ? <ErrorState error={rate.error} /> : null}
    </>
  );
}

type MissingProps = {
  saved: ArticleFeedback;
  comment: string;
  onComment: (comment: string) => void;
  isPending: boolean;
  onSave: () => void;
};

function WhatIsMissing({ saved, comment, onComment, isPending, onSave }: MissingProps) {
  if (saved.comment) {
    return (
      <p className="wrap-break-word whitespace-pre-wrap text-muted-foreground">
        You wrote: “{saved.comment}”
      </p>
    );
  }
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (comment.trim()) onSave();
      }}
    >
      <Field>
        <FieldLabel htmlFor="article-missing">What is missing? (optional)</FieldLabel>
        <Textarea
          id="article-missing"
          rows={2}
          className="max-h-60"
          maxLength={1000}
          value={comment}
          onChange={(event) => onComment(event.target.value)}
          aria-describedby="article-missing-help"
        />
        <FieldDescription id="article-missing-help">
          The people who look after the article can read it, but do not see your name.
        </FieldDescription>
        <Button type="submit" size="sm" variant="outline" disabled={isPending || !comment.trim()}>
          Send comment
        </Button>
      </Field>
    </form>
  );
}

const REPORTED_ID = "article-reported";

const schema = z.object({
  reason: z.enum(["outdated", "incorrect"], "Choose what is wrong"),
  comment: z
    .string()
    .trim()
    .min(3, "Say what is wrong, so that somebody can correct it")
    .max(1000, "Keep this within 1,000 characters"),
});

function ReportDialog({ article }: { article: Article }) {
  const report = useReportArticle(article.id);
  const [open, setOpen] = useState(false);
  const form = useForm({ resolver: zodResolver(schema), defaultValues: { comment: "" } });
  const { errors } = form.formState;
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        report.reset();
        setOpen(next);
      }}
    >
      <DialogTrigger asChild>
        <Button variant="ghost" size="sm">
          <Flag aria-hidden /> Report a problem
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="text-lg">Report a problem with this article</DialogTitle>
          <DialogDescription>
            Its owner and the reviewers see your report, but not your name.
          </DialogDescription>
        </DialogHeader>
        <form
          noValidate
          onSubmit={form.handleSubmit(async (values) => {
            try {
              await report.mutateAsync(values);
            } catch {
              return; // Shown in the form.
            }
            // The button that opened the dialog is gone then, so the note takes its place.
            setOpen(false);
            requestAnimationFrame(() => document.getElementById(REPORTED_ID)?.focus());
          })}
        >
          <FieldGroup>
            {report.error ? <ErrorState error={report.error} /> : null}
            <fieldset aria-describedby="report-reason-error">
              <legend className="mb-2 text-sm font-medium">What is wrong with it?</legend>
              <div className="space-y-2">
                {(Object.keys(PROBLEMS) as ArticleProblem[]).map((value) => (
                  <label
                    key={value}
                    className="flex cursor-pointer items-start gap-2 rounded-lg border p-2.5 has-checked:border-primary has-checked:bg-primary/5"
                  >
                    <input
                      type="radio"
                      value={value}
                      className="mt-1 accent-primary"
                      {...form.register("reason")}
                    />
                    <span>
                      <span className="block text-sm font-medium">{PROBLEMS[value].label}</span>
                      <span className="block text-xs text-muted-foreground">
                        {PROBLEMS[value].help}
                      </span>
                    </span>
                  </label>
                ))}
              </div>
              <FieldError id="report-reason-error" errors={[errors.reason]} className="mt-1" />
            </fieldset>
            <Field data-invalid={!!errors.comment}>
              <FieldLabel htmlFor="report-comment">What should be different</FieldLabel>
              <Textarea
                id="report-comment"
                rows={4}
                className="max-h-60"
                aria-invalid={!!errors.comment}
                aria-describedby="report-comment-help report-comment-error"
                {...form.register("comment")}
              />
              <FieldDescription id="report-comment-help">
                Do not include passwords or customer data.
              </FieldDescription>
              <FieldError id="report-comment-error" errors={[errors.comment]} />
            </Field>
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={report.isPending}>
                {report.isPending ? "Sending…" : "Send report"}
              </Button>
            </div>
          </FieldGroup>
        </form>
      </DialogContent>
    </Dialog>
  );
}

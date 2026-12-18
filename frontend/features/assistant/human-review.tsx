"use client";

import { Bot, UserCheck, UserPen } from "lucide-react";
import Link from "next/link";

import { Markdown } from "@/components/markdown";
import { Badge } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Review, ReviewLabel, ReviewVerdict } from "@/types/api";

/** The five verdicts of decision D1, in the order in which they are offered. */
export const VERDICTS: Record<ReviewVerdict, { label: string; description: string }> = {
  correct: { label: "Correct", description: "Right and complete. Nothing needs to change." },
  partially_correct: {
    label: "Partially correct",
    description: "Right in part, but something is missing or wrong.",
  },
  incorrect: { label: "Incorrect", description: "The answer is wrong and should not be followed." },
  insufficient: {
    label: "Not enough evidence",
    description: "The company documents held too little to answer the question.",
  },
  not_applicable: {
    label: "Not applicable",
    description:
      "The question needed something other than an answer, such as access or a decision.",
  },
};

/** "Knowledge-base approved" is the label of a source: an article, never an AI answer. */
const LABELS: Record<ReviewLabel, { text: string; icon: typeof Bot; className: string }> = {
  ai_generated: { text: "AI-generated", icon: Bot, className: "border-ai/30 bg-card text-ai" },
  human_reviewed: {
    text: "Human-reviewed",
    icon: UserCheck,
    className: "border-person/30 bg-card text-person",
  },
  human_corrected: {
    text: "Human-corrected",
    icon: UserPen,
    className: "border-person/30 bg-card text-person",
  },
};

/** Who stands behind an answer. Always text, never colour alone. */
export function ReviewLabelBadge({ label }: { label: ReviewLabel }) {
  const { text, icon: Icon, className } = LABELS[label];
  return (
    <Badge variant="outline" className={className}>
      <Icon aria-hidden /> {text}
    </Badge>
  );
}

type Shown = Pick<
  Review,
  "verdict" | "corrected_answer" | "explanation" | "created_at" | "label"
> & {
  reviewer: string;
  /** In the chat: the ticket the review was made on. */
  ticket?: { id: string; number: string };
};

/**
 * A person's review, shown under the AI answer it is about. The answer above stays exactly as the
 * AI wrote it; this block is written by a person and looks like it.
 */
export function HumanReviewCard({
  review,
  by = "senior employee",
  className,
}: {
  review: Shown;
  by?: "senior employee" | "reviewer";
  className?: string;
}) {
  return (
    <section
      aria-label="Human review"
      className={cn("rounded-xl border border-person/20 bg-person-soft px-4 py-3", className)}
    >
      <header className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
        <UserCheck aria-hidden className="size-4 text-person" />
        <span className="font-semibold text-person">Human review · {review.reviewer}</span>
        <ReviewLabelBadge label={review.label} />
        <time dateTime={review.created_at} className="ml-auto text-xs text-muted-foreground">
          {formatDateTime(review.created_at)}
        </time>
      </header>
      <p className="mt-1 text-xs text-muted-foreground">
        Written by a {by}, not by the AI. The AI answer above is unchanged.
      </p>
      <p className="mt-2 text-sm">
        Verdict: <strong>{VERDICTS[review.verdict].label}</strong>
      </p>
      {review.corrected_answer && (
        <div className="mt-3">
          <h3 className="text-sm font-semibold">Corrected answer</h3>
          <div className="mt-1 rounded-lg border bg-card px-3 py-2">
            <Markdown keepLines>{review.corrected_answer}</Markdown>
          </div>
        </div>
      )}
      {review.explanation && (
        <div className="mt-3">
          <h3 className="text-sm font-semibold">What was missing or wrong</h3>
          <p className="mt-1 text-sm wrap-break-word whitespace-pre-wrap">{review.explanation}</p>
        </div>
      )}
      {review.ticket && (
        <p className="mt-3 border-t border-person/15 pt-2 text-sm">
          <Link
            href={`/tickets/${review.ticket.id}`}
            className="font-medium text-primary underline underline-offset-3"
          >
            Open ticket {review.ticket.number}
          </Link>
        </p>
      )}
    </section>
  );
}

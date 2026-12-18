"use client";

import { Bot, CircleCheck, ClipboardCheck } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";

import { Markdown } from "@/components/markdown";
import { Button } from "@/components/ui/button";
import { ApprovedBadge } from "@/features/articles/shared";
import { ReviewForm } from "@/features/assistant/review-form";
import type { AnswerReview, SharedAnswer, Ticket } from "@/types/api";

import { useReviewAnswer } from "./queries";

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
  const review = useReviewAnswer(ticket.id);
  const [open, setOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const titleId = `review-${messageId}`;
  const formId = `review-form-${messageId}`;
  const close = () => {
    setOpen(false);
    review.reset(); // An old problem does not come back with the next review.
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
            id={messageId}
            latest={latest}
            asker={ticket.created_by.name}
            onSave={(values) => review.mutateAsync({ messageId, ...values })}
            isSaving={review.isPending}
            error={review.error}
            onDone={close}
            onCancel={close}
            note={<ArticleNote ticket={ticket} />}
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
            None: no approved company document or article was used for this answer.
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
                {source.article_id && <ApprovedBadge className="mt-1" />}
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

/** The button itself is beside the resolution, where the article starts from. */
function ArticleNote({ ticket }: { ticket: Ticket }) {
  return (
    <p className="text-sm text-muted-foreground">
      {ticket.article ? (
        <>
          This ticket already has an article,{" "}
          <Link
            href={`/articles/${ticket.article.id}`}
            target="_blank"
            className="font-medium wrap-break-word text-primary underline underline-offset-3"
          >
            {ticket.article.title} <span className="sr-only">(in a new tab)</span>
          </Link>
          . Your corrected answer is not added to it.
        </>
      ) : ticket.article_owner ? (
        "This ticket already has an article, which is not open to you. Your corrected answer is not added to it."
      ) : (
        "To share the solution with other employees, choose “Propose article” below the resolution once the ticket is resolved. Your corrected answer is filled in there."
      )}
    </p>
  );
}

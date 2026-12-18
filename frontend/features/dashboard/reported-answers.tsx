"use client";

import { ClipboardCheck, Flag } from "lucide-react";
import { useRef, useState } from "react";

import { FilterChip } from "@/components/filter-chip";
import { EmptyState, ErrorState, LoadingRows, LoadMore } from "@/components/states";
import { Button } from "@/components/ui/button";
import { AIAnswer } from "@/features/assistant/ai-answer";
import { REPORT_REASONS } from "@/features/assistant/answer-feedback";
import { HumanReviewCard } from "@/features/assistant/human-review";
import { ReviewForm } from "@/features/assistant/review-form";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { AnswerReport } from "@/types/api";

import { EvaluationCase } from "./evaluation-case";
import { useReports, useReviewReport } from "./queries";

/**
 * Reported AI answers for reviewers. Each shows only the reported question and answer; the rest of
 * the conversation and the reporter's name stay private (D15). A review closes the report.
 */
export function ReportedAnswers() {
  const [status, setStatus] = useState<AnswerReport["status"]>("open");
  const [reviewing, setReviewing] = useState<AnswerReport>();
  const heading = useRef<HTMLHeadingElement>(null);
  const reports = useReports(status);
  const loaded = reports.data?.pages.flatMap((page) => page.items) ?? [];
  const total = reports.data?.pages[0]?.total ?? 0;
  // A report that another reviewer closed leaves the list, but not while somebody reviews it here:
  // their text would be lost.
  const isGone = reviewing && !loaded.some(({ id }) => id === reviewing.id);
  const items = isGone ? [reviewing, ...loaded] : loaded;
  const show = (next: AnswerReport["status"]) => {
    setReviewing(undefined);
    setStatus(next);
  };

  return (
    <section aria-labelledby="reported-answers">
      <div className="mb-3 space-y-2">
        <h2
          id="reported-answers"
          ref={heading}
          tabIndex={-1}
          className="text-lg font-semibold outline-none"
        >
          Reported AI answers
          {status === "open" && total > 0 && (
            <span className="ml-2 text-base font-normal text-muted-foreground tabular-nums">
              {total}
            </span>
          )}
        </h2>
        <p className="text-sm text-muted-foreground">
          Only the reported question and answer are shared with you. The rest of the conversation,
          and who reported it, stay private. The employee sees your review under the answer.
        </p>
        <div role="group" aria-label="Which reports" className="flex gap-1.5">
          <FilterChip text="To review" pressed={status === "open"} onClick={() => show("open")} />
          <FilterChip
            text="Reviewed"
            pressed={status === "closed"}
            onClick={() => show("closed")}
          />
        </div>
      </div>
      {reports.isPending ? (
        <LoadingRows rows={2} />
      ) : !reports.data ? (
        <ErrorState error={reports.error} onRetry={() => reports.refetch()} />
      ) : items.length === 0 ? (
        <NoReports status={status} />
      ) : (
        <ul className="space-y-4">
          {items.map((report) => (
            <li key={report.id}>
              <Report
                report={report}
                isReviewing={report.id === reviewing?.id}
                onReview={() => setReviewing(report)}
                onClose={() => setReviewing(undefined)}
                // An open report leaves the list with its review, and the button with it.
                onReviewed={() => status === "open" && heading.current?.focus()}
              />
            </li>
          ))}
        </ul>
      )}
      <LoadMore list={reports} label="Show more reported answers" className="mt-3" />
    </section>
  );
}

function NoReports({ status }: { status: AnswerReport["status"] }) {
  return status === "open" ? (
    <EmptyState icon={Flag} title="No reported answers">
      When an employee reports an AI answer as inaccurate, unsafe or outdated, it appears here.
    </EmptyState>
  ) : (
    <EmptyState icon={ClipboardCheck} title="No reviewed reports yet">
      Reported answers are kept here after a reviewer has checked them.
    </EmptyState>
  );
}

type ReportProps = {
  report: AnswerReport;
  isReviewing: boolean;
  onReview: () => void;
  onClose: () => void;
  onReviewed: () => void;
};

function Report({ report, isReviewing, onReview, onClose, onReviewed }: ReportProps) {
  const toggle = useRef<HTMLButtonElement>(null);
  const formId = `report-review-${report.id}`;
  const { review } = report;
  const reason = REPORT_REASONS[report.reason].label;
  const close = () => {
    onClose();
    // The form disappears, so keyboard users continue from the button that opened it.
    toggle.current?.focus({ preventScroll: true });
  };
  return (
    <article
      aria-label={`Answer reported as ${reason.toLowerCase()}`}
      className="space-y-3 rounded-xl border bg-card p-4"
    >
      <p className="flex flex-wrap items-center gap-x-2 text-sm">
        <span className="inline-flex items-center gap-1 rounded-md bg-warning-soft px-1.5 py-0.5 text-xs font-semibold text-warning">
          <Flag aria-hidden className="size-3" /> {reason}
        </span>
        <span className="text-muted-foreground">Reported {formatDateTime(report.created_at)}</span>
      </p>
      {report.details && (
        <blockquote className="border-l-2 pl-3 text-sm wrap-break-word whitespace-pre-wrap">
          {report.details}
        </blockquote>
      )}
      <div>
        <h3 className="text-xs text-muted-foreground">Question</h3>
        <p className="text-sm wrap-break-word whitespace-pre-wrap">
          {report.question ?? "The question is not available."}
        </p>
      </div>
      {report.answer && (
        <AIAnswer answer={report.answer} question={report.question} reviewLabel={review?.label} />
      )}
      {review && (
        <HumanReviewCard review={{ ...review, reviewer: review.reviewer.name }} by="reviewer" />
      )}
      <div className="flex flex-wrap gap-2">
        <Button
          ref={toggle}
          variant="outline"
          aria-expanded={isReviewing}
          aria-controls={isReviewing ? formId : undefined}
          onClick={isReviewing ? close : onReview}
        >
          <ClipboardCheck aria-hidden />
          {isReviewing ? "Close review" : review ? "Review again" : "Review this answer"}
        </Button>
        {review && report.question && <EvaluationCase id={report.id} question={report.question} />}
      </div>
      {isReviewing && (
        <div id={formId} className="border-t pt-4">
          <ReportReview
            report={report}
            onCancel={close}
            onDone={() => {
              close();
              onReviewed();
            }}
          />
        </div>
      )}
    </article>
  );
}

type ReportReviewProps = { report: AnswerReport; onDone: () => void; onCancel: () => void };

function ReportReview({ report, onDone, onCancel }: ReportReviewProps) {
  const save = useReviewReport(report);
  const wasFaster = save.error instanceof ApiError && save.error.code === "ALREADY_REVIEWED";
  let note = "This closes the report. The AI answer itself never changes.";
  if (report.review) note = "Every review is kept, and the latest one counts.";
  if (wasFaster) {
    note =
      "Read the other review under “Reviewed”, where you can review the answer again. Copy your text first, if you still need it.";
  }
  return (
    <ReviewForm
      id={report.id}
      latest={report.review}
      asker="The employee"
      onSave={save.mutateAsync}
      isSaving={save.isPending}
      error={save.error}
      onDone={onDone}
      onCancel={onCancel}
      note={<p className="text-sm text-muted-foreground">{note}</p>}
    />
  );
}

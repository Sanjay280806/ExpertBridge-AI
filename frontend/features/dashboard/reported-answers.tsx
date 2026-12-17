"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import { Flag } from "lucide-react";

import { EmptyState, ErrorState, LoadingRows, LoadMore } from "@/components/states";
import { AIAnswer } from "@/features/assistant/ai-answer";
import { REPORT_REASONS } from "@/features/assistant/answer-feedback";
import { api, nextOffset } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { AnswerReport, Page } from "@/types/api";

/**
 * Reported AI answers for reviewers, read-only. Each shows only the reported question and answer;
 * the rest of the conversation and the reporter's name stay private (D15).
 */
export function ReportedAnswers() {
  const reports = useInfiniteQuery({
    queryKey: ["reports", "open"],
    queryFn: ({ pageParam }) =>
      api<Page<AnswerReport>>(`/reports?limit=5&offset=${pageParam}&status=open`),
    initialPageParam: 0,
    getNextPageParam: nextOffset,
  });
  const items = reports.data?.pages.flatMap((page) => page.items) ?? [];
  const total = reports.data?.pages[0]?.total ?? 0;

  return (
    <section aria-labelledby="reported-answers">
      <div className="mb-3">
        <h2 id="reported-answers" className="text-lg font-semibold">
          Reported AI answers
          {total > 0 && (
            <span className="ml-2 text-base font-normal text-muted-foreground tabular-nums">
              {total}
            </span>
          )}
        </h2>
        <p className="text-sm text-muted-foreground">
          Only the reported question and answer are shared with you. The rest of the conversation,
          and who reported it, stay private.
        </p>
      </div>
      {reports.isPending ? (
        <LoadingRows rows={2} />
      ) : reports.isError ? (
        <ErrorState error={reports.error} onRetry={() => reports.refetch()} />
      ) : items.length === 0 ? (
        <EmptyState icon={Flag} title="No reported answers">
          When an employee reports an AI answer as inaccurate, unsafe or outdated, it appears here.
        </EmptyState>
      ) : (
        <ul className="space-y-4">
          {items.map((report) => (
            <li key={report.id}>
              <article
                aria-label={`Answer reported as ${REPORT_REASONS[report.reason].label.toLowerCase()}`}
                className="space-y-3 rounded-xl border bg-card p-4"
              >
                <p className="flex flex-wrap items-center gap-x-2 text-sm">
                  <span className="inline-flex items-center gap-1 rounded-md bg-warning-soft px-1.5 py-0.5 text-xs font-semibold text-warning">
                    <Flag aria-hidden className="size-3" /> {REPORT_REASONS[report.reason].label}
                  </span>
                  <span className="text-muted-foreground">
                    Reported {formatDateTime(report.created_at)}
                  </span>
                </p>
                {report.details && (
                  <blockquote className="border-l-2 pl-3 text-sm whitespace-pre-wrap">
                    {report.details}
                  </blockquote>
                )}
                <div>
                  <h3 className="text-xs text-muted-foreground">Question</h3>
                  <p className="text-sm wrap-break-word whitespace-pre-wrap">
                    {report.question ?? "The question is not available."}
                  </p>
                </div>
                {report.answer && <AIAnswer answer={report.answer} question={report.question} />}
              </article>
            </li>
          ))}
        </ul>
      )}
      <LoadMore list={reports} label="Show more reported answers" className="mt-3" />
    </section>
  );
}

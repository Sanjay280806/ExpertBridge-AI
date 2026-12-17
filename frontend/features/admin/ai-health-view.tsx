"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { CircleCheck, FileWarning, Gauge } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader, Pager } from "@/components/states";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/features/admin/status-view";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { AIHealth, EvaluationRun, IngestionHealth } from "@/types/api";

const FAILED_PER_PAGE = 10;
const EVALUATION_COMMAND = "docker compose exec backend python -m app.evaluation --answers";

export function AIHealthView() {
  const [offset, setOffset] = useState(0);
  const ai = useQuery({
    queryKey: ["admin-health-ai"],
    queryFn: () => api<AIHealth>("/admin/health/ai"),
    refetchInterval: 10_000,
  });
  const ingestion = useQuery({
    queryKey: ["admin-health-ingestion", offset],
    queryFn: () =>
      api<IngestionHealth>(`/admin/health/ingestion?limit=${FAILED_PER_PAGE}&offset=${offset}`),
    placeholderData: keepPreviousData,
    refetchInterval: 10_000,
  });

  return (
    <>
      <PageHeader
        title="AI health"
        description="Whether the AI can answer right now, and how well it answered the fixed test questions. Updates every 10 seconds."
      />
      <div className="space-y-8">
        <section aria-labelledby="parts">
          <h2 id="parts" className="mb-3 font-semibold">
            Parts the answers depend on
          </h2>
          {ai.isPending || ingestion.isPending ? (
            <LoadingRows rows={3} />
          ) : ai.isError || ingestion.isError ? (
            <ErrorState
              error={ai.error ?? ingestion.error}
              onRetry={() => void Promise.all([ai.refetch(), ingestion.refetch()])}
            />
          ) : (
            <ul className="grid gap-4 md:grid-cols-3">
              <Part title="AI model" state={ai.data.model_status}>
                <Fact label="Provider">{ai.data.provider}</Fact>
                <Fact label="Model">{ai.data.model ?? "Not set up"}</Fact>
                <Fact label="Prompt">{ai.data.prompt_version}</Fact>
              </Part>
              <Part title="Document search" state={ai.data.search_status}>
                <Fact label="Search model">{ai.data.search_model.split("/").at(-1)}</Fact>
                <Fact label="Minimum relevance">{ai.data.min_relevance}</Fact>
                <Fact label="Documents used by the AI">{ai.data.documents_in_use}</Fact>
              </Part>
              <Part title="Document worker" state={ingestion.data.worker_status}>
                <Fact label="Waiting">{ingestion.data.counts.pending}</Fact>
                <Fact label="Processing">{ingestion.data.counts.processing}</Fact>
                <Fact label="Ready">{ingestion.data.counts.indexed}</Fact>
                <Fact label="Failed">{ingestion.data.counts.failed}</Fact>
              </Part>
            </ul>
          )}
        </section>

        <section aria-labelledby="failed">
          <h2 id="failed" className="mb-3 font-semibold">
            Documents that could not be processed
          </h2>
          {ingestion.isPending ? (
            <LoadingRows rows={2} />
          ) : ingestion.isError ? null : ingestion.data.failed.total === 0 ? (
            <EmptyState icon={CircleCheck} title="No failed documents">
              Every uploaded document was processed, or is still waiting for the worker.
            </EmptyState>
          ) : (
            <>
              <ul className="divide-y rounded-xl border bg-card">
                {ingestion.data.failed.items.map((source) => (
                  <li key={source.id} className="flex gap-3 px-4 py-3">
                    <FileWarning aria-hidden className="mt-0.5 size-5 shrink-0 text-destructive" />
                    <div className="min-w-0">
                      <p className="font-medium wrap-break-word">{source.title}</p>
                      <p className="text-sm text-muted-foreground">
                        {source.file_name} · uploaded {formatDateTime(source.uploaded_at)}
                      </p>
                      {source.error_message && (
                        <p className="mt-1 text-sm">{source.error_message}</p>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
              <Pager
                offset={offset}
                limit={FAILED_PER_PAGE}
                total={ingestion.data.failed.total}
                onChange={setOffset}
              />
              <Button asChild variant="outline" className="mt-3">
                <Link href="/admin/knowledge">Open company documents</Link>
              </Button>
            </>
          )}
        </section>

        <section aria-labelledby="evaluation">
          <h2 id="evaluation" className="mb-1 font-semibold">
            Latest evaluation
          </h2>
          <p className="mb-3 text-sm text-muted-foreground">
            Fixed test questions with known answers, some of which the documents do not cover. A
            source shows where an answer comes from, but does not prove that it is right.
          </p>
          {ai.isPending ? (
            <LoadingRows rows={2} />
          ) : ai.isError ? null : ai.data.latest_evaluation ? (
            <Evaluation run={ai.data.latest_evaluation} />
          ) : (
            <EmptyState icon={Gauge} title="No evaluation has been run yet">
              Run <code className="font-mono text-xs">{EVALUATION_COMMAND}</code> in the project
              folder. The result appears here.
            </EmptyState>
          )}
        </section>
      </div>
    </>
  );
}

function Part({ title, state, children }: { title: string; state: string; children: ReactNode }) {
  return (
    <li className="rounded-xl border bg-card p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h3 className="font-medium">{title}</h3>
        <StatusBadge state={state} />
      </div>
      <dl className="space-y-1 text-sm">{children}</dl>
    </li>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right font-medium wrap-anywhere tabular-nums">{children}</dd>
    </div>
  );
}

function Evaluation({ run }: { run: EvaluationRun }) {
  const s = run.summary;
  const withAnswers = run.kind === "answers";
  return (
    <div className="rounded-xl border bg-card p-4">
      <p className="text-sm text-muted-foreground">
        {formatDateTime(run.created_at)} · {withAnswers ? "Search and answers" : "Search only"} ·{" "}
        {run.question_count} questions
        {withAnswers && ` · ${run.answer_model} (${run.prompt_version})`}
      </p>
      <dl className="mt-3 grid gap-x-8 gap-y-1 text-sm sm:grid-cols-2">
        <Fact label="Correct document found">
          {s.found} of {s.answerable}
        </Fact>
        <Fact label="Correct document ranked first">
          {s.ranked_first} of {s.answerable}
        </Fact>
        <Fact label="Unanswerable, stopped by the search">
          {s.stopped_by_search} of {s.unanswerable}
        </Fact>
        {withAnswers && (
          <>
            <Fact label="Answered with the correct source">
              {s.answered_with_correct_source} of {s.answerable}
            </Fact>
            <Fact label="Unanswerable, correctly refused">
              {s.correctly_refused} of {s.unanswerable}
            </Fact>
            <Fact label="No answer from the model">{s.no_answer}</Fact>
            <Fact label="Median time for one answer">
              {s.median_seconds != null ? `${s.median_seconds} s` : "–"}
            </Fact>
          </>
        )}
      </dl>
      {s.missing_documents.length > 0 && (
        <p role="note" className="mt-3 rounded-lg bg-warning-soft px-3 py-2 text-sm text-warning">
          Not available when the run started, so not searched: {s.missing_documents.join(", ")}.
          Results are lower because of this.
        </p>
      )}
    </div>
  );
}

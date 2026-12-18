"use client";

import { Gauge, History, Share2 } from "lucide-react";
import { type FormEvent, useId, useState } from "react";

import { EmptyState, ErrorState, LoadingRows } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Section } from "@/features/dashboard/section";
import { ApiError } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";
import type { ConfidenceStage, ConfidenceSubject, ProgressEvent } from "@/types/api";

import {
  CONFIDENCE,
  confidenceText,
  useLearningSettings,
  useMyConfidence,
  useMyHistory,
  useRecordConfidence,
  useSetSharing,
  useSharing,
} from "./queries";

/** What a person did, newest first. Used for your own page and for a mentor you share with. */
export function HistoryList({ events }: { events: ProgressEvent[] }) {
  return (
    <ol className="divide-y rounded-xl border bg-card">
      {events.map((event, index) => (
        <li
          key={`${event.kind}-${event.at}-${index}`}
          className="flex flex-wrap justify-between gap-x-4 gap-y-1 px-4 py-3 text-sm"
        >
          <span>{event.text}</span>
          <time dateTime={event.at} className="text-muted-foreground">
            {formatDateTime(event.at)}
          </time>
        </li>
      ))}
    </ol>
  );
}

export function MyHistory() {
  const history = useMyHistory();
  return (
    <Section title="Your learning over time" description="What you did, newest first.">
      {history.isPending && <LoadingRows rows={3} />}
      {history.isError && <ErrorState error={history.error} onRetry={() => history.refetch()} />}
      {history.data &&
        (history.data.length > 0 ? (
          <HistoryList events={history.data} />
        ) : (
          <EmptyState icon={History} title="Nothing yet">
            Enrol in a module or rate a skill, and each step appears here.
          </EmptyState>
        ))}
    </Section>
  );
}

/** Consent: your mentor sees your progress only while this is on, and you can stop at once. */
export function SharingCard() {
  const sharing = useSharing();
  const change = useSetSharing();
  if (sharing.isPending) return <LoadingRows rows={1} />;
  if (sharing.isError) {
    return <ErrorState error={sharing.error} onRetry={() => sharing.refetch()} />;
  }
  const { mentor, shared, shared_since } = sharing.data;
  const checked = change.isPending ? change.variables : shared;
  return (
    <section aria-labelledby="sharing" className="rounded-xl border bg-card p-4">
      <h2 id="sharing" className="flex items-center gap-2 font-semibold">
        <Share2 aria-hidden className="size-4" /> Share with your mentor
      </h2>
      {mentor ? (
        <>
          <label className="mt-2 flex w-fit items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="size-4 accent-primary"
              checked={checked}
              disabled={change.isPending}
              onChange={(event) => change.mutate(event.target.checked)}
            />
            Let {mentor.name} see my progress
          </label>
          <p className="mt-1 text-sm text-muted-foreground">
            {shared && shared_since
              ? `Shared since ${formatDate(shared_since)}. Your mentor sees your skills, modules, quiz results and this timeline, never your confidence answers. Untick to stop at once.`
              : "Off: only you see this page. Your mentor sees your skills, modules, quiz results and timeline only while this is on."}
          </p>
        </>
      ) : (
        <p className="mt-1 text-sm text-muted-foreground">
          You do not have a mentor yet. Once an administrator assigns one, you can choose to share
          your progress with them.
        </p>
      )}
    </section>
  );
}

const QUESTION: Record<ConfidenceSubject, Record<ConfidenceStage, string>> = {
  module: {
    before: "Before you start: how confident are you with this topic?",
    after: "Now that you finished: how confident are you with this topic?",
  },
  ticket: {
    before: "Before you asked: how confident were you with this problem?",
    after: "Now that it is resolved: how confident are you with this problem?",
  },
};

/**
 * The optional before and after questions (D19). Shown only when the organisation switched them
 * on, only to the person themselves, and only what can be answered now.
 */
export function ConfidenceCard({
  subjectType,
  subjectId,
  finished,
}: {
  subjectType: ConfidenceSubject;
  subjectId: string;
  /** The module is completed, or the ticket is resolved or closed. */
  finished: boolean;
}) {
  const settings = useLearningSettings();
  const on = settings.data?.confidence_checks === true;
  const answers = useMyConfidence(on);
  if (!on || !answers.data) return null;
  const mine = answers.data.filter(
    (item) => item.subject_type === subjectType && item.subject_id === subjectId,
  );
  const answered = new Map(mine.map((item) => [item.stage, item.rating]));
  // A ticket is asked about only once it is resolved, "before" looking back.
  const stages: ConfidenceStage[] = finished
    ? ["before", "after"]
    : subjectType === "module"
      ? ["before"]
      : [];
  if (stages.length === 0) return null;
  return (
    <section aria-labelledby={`confidence-${subjectId}`} className="rounded-xl border bg-card p-4">
      <h2 id={`confidence-${subjectId}`} className="flex items-center gap-2 font-semibold">
        <Gauge aria-hidden className="size-4" /> How confident do you feel?
      </h2>
      <p className="mb-3 text-sm text-muted-foreground">
        Optional. Only you see your answers: they are never shared with your mentor or used to judge
        you.
      </p>
      <div className="space-y-4">
        {stages.map((stage) =>
          answered.has(stage) ? (
            <p key={stage} className="text-sm">
              {stage === "before" ? "Before" : "After"}:{" "}
              <span className="font-medium">{confidenceText(answered.get(stage)!)}</span>
            </p>
          ) : (
            <ConfidenceQuestion
              key={stage}
              subjectType={subjectType}
              subjectId={subjectId}
              stage={stage}
            />
          ),
        )}
      </div>
    </section>
  );
}

function ConfidenceQuestion({
  subjectType,
  subjectId,
  stage,
}: {
  subjectType: ConfidenceSubject;
  subjectId: string;
  stage: ConfidenceStage;
}) {
  const id = useId();
  const record = useRecordConfidence();
  const [rating, setRating] = useState<number | null>(null);
  const [missing, setMissing] = useState(false);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (rating === null) {
      setMissing(true);
      return;
    }
    record.mutate({ subject_type: subjectType, subject_id: subjectId, stage, rating });
  }

  return (
    <form onSubmit={submit} noValidate>
      <fieldset aria-describedby={missing ? `${id}-missing` : undefined}>
        <legend className="mb-2 text-sm font-medium">{QUESTION[subjectType][stage]}</legend>
        <div className="flex flex-wrap gap-x-4 gap-y-2">
          {Object.entries(CONFIDENCE).map(([value, label]) => (
            <label key={value} className="flex items-center gap-1.5 text-sm">
              <input
                type="radio"
                name={`${id}-rating`}
                value={value}
                className="size-4 accent-primary"
                checked={rating === Number(value)}
                onChange={() => {
                  setRating(Number(value));
                  setMissing(false);
                }}
              />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      {missing && (
        <p id={`${id}-missing`} className="mt-1 text-sm text-destructive">
          Choose how confident you feel
        </p>
      )}
      {record.error && (
        <p role="alert" className="mt-1 text-sm text-destructive">
          {record.error instanceof ApiError ? record.error.message : "Could not save your answer."}
        </p>
      )}
      <Button
        type="submit"
        size="sm"
        variant="outline"
        className="mt-3"
        disabled={record.isPending}
      >
        {record.isPending ? "Saving…" : "Save answer"}
      </Button>
    </form>
  );
}

/** Your own answers, never anyone else's. Shown only when there are some. */
export function MyConfidence() {
  const answers = useMyConfidence();
  if (answers.isError) {
    return <ErrorState error={answers.error} onRetry={() => answers.refetch()} />;
  }
  if (!answers.data?.length) return null;
  type Row = { title: string; before?: number; after?: number };
  const bySubject = new Map<string, Row>();
  for (const item of answers.data) {
    const row: Row = bySubject.get(item.subject_id) ?? { title: item.subject_title };
    row[item.stage] = item.rating;
    bySubject.set(item.subject_id, row);
  }
  return (
    <Section
      title="Your confidence"
      description="How confident you felt before and after. Only you see this."
    >
      <ul className="divide-y rounded-xl border bg-card">
        {[...bySubject.entries()].map(([subjectId, row]) => (
          <li key={subjectId} className="px-4 py-3 text-sm">
            <span className="block font-medium">{row.title}</span>
            <span className="text-muted-foreground">
              Before: {row.before ? confidenceText(row.before) : "not answered"} · After:{" "}
              {row.after ? confidenceText(row.after) : "not answered"}
            </span>
          </li>
        ))}
      </ul>
    </Section>
  );
}

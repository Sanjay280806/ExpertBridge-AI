"use client";

import { Check, Flag } from "lucide-react";

import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { formatDateTime } from "@/lib/format";
import type { Article, ArticleQuality } from "@/types/api";

import { useCloseReports } from "./queries";
import { PROBLEMS } from "./shared";

/** Reports of readers, for the people who look after the article. Nobody is named. */
export function OpenReports({ article }: { article: Article }) {
  const close = useCloseReports(article.id);
  const { open_flags: flags, allowed_actions, next_version } = article;
  if (flags.length === 0) return null;
  const canRevise = allowed_actions.includes("new_version");
  return (
    <section
      aria-labelledby="article-reports"
      className="space-y-3 rounded-xl border border-warning/30 bg-warning-soft p-4 text-sm"
    >
      <h2 id="article-reports" className="flex items-center gap-1.5 font-semibold text-warning">
        <Flag aria-hidden className="size-4" />
        {flags.length === 1 ? "A reader reported this article" : `${flags.length} open reports`}
      </h2>
      <ul className="space-y-2">
        {flags.map(({ id, reason, comment, version, created_at }) => (
          <li key={id} className="rounded-lg border bg-card px-3 py-2">
            <p className="flex flex-wrap items-baseline gap-x-2">
              <span className="font-medium">{PROBLEMS[reason].label}</span>
              <span className="text-xs text-muted-foreground">
                Version {version}, {formatDateTime(created_at)}
              </span>
            </p>
            <p className="wrap-break-word whitespace-pre-wrap">{comment}</p>
          </li>
        ))}
      </ul>
      <p>
        {canRevise && "Write a new version to correct it. "}
        {next_version && "A new version is being written. "}
        The reports are closed when a new version is approved or the article is archived.
      </p>
      {allowed_actions.includes("close_flags") && (
        <Button
          variant="outline"
          size="sm"
          disabled={close.isPending}
          // Only those on the page: a report that came in since stays open.
          onClick={() => close.mutate({ flag_ids: flags.map(({ id }) => id) })}
        >
          <Check aria-hidden /> Nothing to correct, close {flags.length === 1 ? "it" : "them"}
        </Button>
      )}
      {close.error ? <ErrorState error={close.error} /> : null}
    </section>
  );
}

const times = (number: number) => (number === 1 ? "once" : `${number} times`);

/** How useful the article is, for the people who look after it. */
export function UsageAndRatings({ quality }: { quality: ArticleQuality }) {
  const { helpful, not_helpful, comments, views, citations } = quality;
  const isRated = helpful + not_helpful > 0;
  return (
    <section
      aria-labelledby="article-usage"
      className="space-y-2 rounded-xl border bg-card p-4 text-sm"
    >
      <h2 id="article-usage" className="font-semibold">
        Use and ratings
      </h2>
      <p>
        {views === 0 ? "Readers have not opened it yet." : `Readers opened it ${times(views)}.`}{" "}
        {citations === 0
          ? "No AI answer has used it yet."
          : `${citations === 1 ? "1 AI answer" : `${citations} AI answers`} used it.`}
      </p>
      <p>
        {isRated
          ? `Ratings of this version: ${helpful} helpful, ${not_helpful} not helpful.`
          : "Nobody has rated this version yet."}
      </p>
      {comments.length > 0 && (
        <details>
          <summary className="cursor-pointer font-medium">What readers missed</summary>
          <ul className="mt-2 space-y-2">
            {comments.map(({ comment, created_at }) => (
              <li key={`${created_at} ${comment}`} className="border-l-2 pl-3">
                <p className="wrap-break-word whitespace-pre-wrap">{comment}</p>
                <p className="text-xs text-muted-foreground">{formatDateTime(created_at)}</p>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

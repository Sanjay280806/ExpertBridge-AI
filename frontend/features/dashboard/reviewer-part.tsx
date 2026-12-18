import { Flag, Inbox, ThumbsUp } from "lucide-react";
import Link from "next/link";

import { EmptyState } from "@/components/states";
import { ArticleRow } from "@/features/articles/article-list";
import type { Dashboard } from "@/types/api";

import { Columns, Figure, Section } from "./section";

/** Articles that wait for a decision, and how employees rate the AI answers (slice 4.7). */
export function ReviewerPart({ reviewer }: { reviewer: NonNullable<Dashboard["reviewer"]> }) {
  const { awaiting_review, reported_articles: reported, ratings } = reviewer;
  return (
    <Columns>
      <Section
        title="Articles to review"
        count={awaiting_review.total}
        link={{ href: "/articles?view=review", label: "All articles to review" }}
      >
        {awaiting_review.total > 0 ? (
          <ul className="divide-y rounded-xl border bg-card">
            {awaiting_review.items.map((article) => (
              <ArticleRow key={article.id} article={article} isQueue />
            ))}
          </ul>
        ) : (
          <EmptyState icon={Inbox} title="Nothing waits for a review">
            Articles appear here by themselves when they are sent for review.
          </EmptyState>
        )}
        {reported > 0 && (
          <p className="mt-3 flex items-center gap-1.5 text-sm">
            <Flag aria-hidden className="size-4 shrink-0 text-warning" />
            <Link
              href="/articles?view=reported"
              className="font-medium text-primary underline underline-offset-3"
            >
              {reported === 1
                ? "Readers reported 1 approved article"
                : `Readers reported ${reported} approved articles`}
            </Link>
          </p>
        )}
      </Section>
      <Section
        title="Ratings of AI answers"
        description="All ratings of all employees together. Nobody is named."
      >
        <Ratings {...ratings} />
      </Section>
    </Columns>
  );
}

function Ratings({ helpful, not_helpful }: { helpful: number; not_helpful: number }) {
  const total = helpful + not_helpful;
  if (total === 0) {
    return (
      <EmptyState icon={ThumbsUp} title="No ratings yet">
        Under every AI answer, the employee can say whether it was helpful. The totals appear here.
      </EmptyState>
    );
  }
  return (
    <dl className="grid grid-cols-3 gap-x-6 rounded-xl border bg-card px-4 py-4">
      <Figure name="Helpful" value={helpful} />
      <Figure name="Not helpful" value={not_helpful} />
      <Figure name="Share found helpful" value={`${Math.round((helpful / total) * 100)}%`} />
    </dl>
  );
}

"use client";

import { ArrowLeft, History } from "lucide-react";
import Link from "next/link";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { isNotFound } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

import { LearningPrivacyNote, QuestionResults } from "./parts";
import { useAttempt } from "./queries";

/** One of your own past quiz attempts, as it was answered (slice 5.5). */
export function AttemptView({ id }: { id: string }) {
  const query = useAttempt(id);
  if (query.isPending) return <LoadingRows rows={5} />;
  if (query.isError) {
    return isNotFound(query.error) ? (
      <>
        <PageHeader
          title="Attempt not found"
          description="You can only see your own quiz attempts."
        />
        <BackTo href="/learning/progress" label="My progress" />
      </>
    ) : (
      <ErrorState error={query.error} onRetry={() => query.refetch()} />
    );
  }
  const { attempt, results } = query.data;
  return (
    <>
      <BackTo href={`/learning/modules/${attempt.module_id}`} label={attempt.module_title} />
      <PageHeader
        title={`Attempt ${attempt.number}: ${attempt.module_title}`}
        description={`${formatDateTime(attempt.attempted_at)}. ${attempt.passed ? "Passed" : "Not passed"} with ${attempt.score} of ${attempt.total_questions} (${attempt.percent}%).`}
        action={
          <Button asChild variant="outline">
            <Link href={`/learning/modules/${attempt.module_id}`}>Take the quiz again</Link>
          </Button>
        }
      />
      <div className="space-y-6">
        <LearningPrivacyNote />
        {results ? (
          <>
            <p className="text-sm text-muted-foreground">
              The questions as they were when you answered them.
            </p>
            <QuestionResults results={results} />
          </>
        ) : (
          <EmptyState icon={History} title="The answers of this attempt were not kept">
            It was made before answers were saved for review. Its score still counts.
          </EmptyState>
        )}
      </div>
    </>
  );
}

function BackTo({ href, label }: { href: string; label: string }) {
  return (
    <Link
      href={href}
      className="mb-4 inline-flex items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
    >
      <ArrowLeft aria-hidden className="size-3.5" /> {label}
    </Link>
  );
}

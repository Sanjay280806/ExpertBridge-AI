"use client";

import {
  BookText,
  Bot,
  Copy,
  FileSearch,
  LifeBuoy,
  Lightbulb,
  MessageCircleQuestion,
  ShieldAlert,
} from "lucide-react";
import Link from "next/link";
import { type ReactNode, useCallback, useRef, useState } from "react";

import { Markdown } from "@/components/markdown";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { APPROVED_LABEL, ApprovedBadge } from "@/features/articles/shared";
import { OpenDocument } from "@/features/knowledge/open-document";
import { formatDateTime } from "@/lib/format";
import { markTerms, termsOf } from "@/lib/terms";
import { cn } from "@/lib/utils";
import { toast } from "sonner";
import type { EvidenceStatus, ReviewLabel, SharedAnswer, Source } from "@/types/api";

import { ReviewLabelBadge } from "./human-review";

type Answer = SharedAnswer;

const EVIDENCE: Record<EvidenceStatus, { label: string; className: string }> = {
  supported: { label: "Supported by company documents", className: "bg-success-soft text-success" },
  partially_supported: { label: "Partly supported", className: "bg-warning-soft text-warning" },
  conflicting: { label: "Sources disagree", className: "bg-warning-soft text-warning" },
  general_knowledge_only: {
    label: "General knowledge only",
    className: "border-ai/30 bg-card text-ai",
  },
  insufficient: { label: "Not enough evidence", className: "bg-warning-soft text-warning" },
};

/** The usual label names documents, so it needs another word when an article was used. */
function evidenceLabel({ evidence_status, sources }: Answer): string {
  const hasArticle = sources.some((source) => source.article_id);
  if (evidence_status === "supported" && hasArticle) return "Supported by company sources";
  return EVIDENCE[evidence_status ?? "insufficient"].label;
}

/** Says who wrote the text, because "not enough evidence" is a fixed text and not from the AI. */
function originOf({ evidence_status, model_asked, no_internal_source }: Answer): string {
  if (evidence_status === "general_knowledge_only") {
    return "AI-generated general knowledge. It is not company policy, so check with your team before you rely on it.";
  }
  if (evidence_status !== "insufficient") return "AI-generated; verify important guidance.";
  if (model_asked === null) return "Standard text, not written by the AI.";
  if (!model_asked) {
    return "Standard text, not written by the AI. No approved document or article fits this question, so the AI model was not asked.";
  }
  return no_internal_source
    ? "Standard text, not written by the AI. No approved document or article fits this question."
    : "Standard text, not written by the AI. The AI model read the closest passages but gave no answer with a valid source.";
}

/** An AI answer, always labelled as one. Also used on tickets, next to human replies. */
export function AIAnswer({
  answer,
  actions,
  escalate,
  feedback,
  question,
  reviewLabel,
}: {
  answer: Answer;
  /** Calculated by the backend from mentors' reviews (slice 3.7). Never changes the answer. */
  reviewLabel?: ReviewLabel | null;
  /** The question, so that its terms can be marked in the sources. */
  question?: string | null;
  actions?: ReactNode;
  /** Shown with the mentor recommendation, when there is one. */
  escalate?: ReactNode;
  /** Rating and reporting, for the person who asked. */
  feedback?: ReactNode;
}) {
  const [selected, setSelected] = useState<number | null>(null);
  const pressed = useRef<HTMLElement | null>(null);
  const showSource = useCallback((number: number) => {
    pressed.current = document.activeElement as HTMLElement | null;
    setSelected(number);
  }, []);
  const status = answer.evidence_status ?? "insufficient";
  const evidence = EVIDENCE[status];
  const general = status === "general_knowledge_only";
  const label = status === "insufficient" ? "AI assistant" : "AI answer";
  const steps = answer.suggested_next_steps ?? [];
  // "Not enough evidence" is a standard text, so it is not called AI-generated until reviewed.
  const shownLabel =
    reviewLabel === "ai_generated" && status === "insufficient" ? null : reviewLabel;

  return (
    <article aria-label={label} className="rounded-xl border border-ai/20 bg-ai-soft">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 pt-3 text-sm">
        <span className="flex items-center gap-1.5 font-semibold text-ai">
          <Bot aria-hidden className="size-4" /> {label}
        </span>
        {shownLabel && <ReviewLabelBadge label={shownLabel} />}
        {answer.simulated && <Badge variant="outline">Simulated</Badge>}
        <Badge variant="outline" className={evidence.className}>
          {evidenceLabel(answer)}
        </Badge>
        {answer.no_internal_source && (
          <Badge variant="outline" className="bg-card text-muted-foreground">
            No relevant internal source found
          </Badge>
        )}
        <time dateTime={answer.created_at} className="ml-auto text-xs text-muted-foreground">
          {formatDateTime(answer.created_at)}
        </time>
      </header>

      {answer.risk_level === "high" && (
        <p
          role="note"
          className="mx-4 mt-2 flex items-start gap-1.5 rounded-lg bg-warning-soft px-3 py-2 text-sm text-warning"
        >
          <ShieldAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
          <span>
            <strong>High risk.</strong> Do not run commands that change data, permissions or servers
            until a mentor has checked your plan.
          </span>
        </p>
      )}

      {answer.summary && (
        <p className="px-4 pt-2 text-sm font-medium">
          <span className="sr-only">Summary: </span>
          {answer.summary}
        </p>
      )}

      {general ? (
        <GeneralExplanation text={answer.content} />
      ) : (
        <div className="px-4 py-3">
          {status === "conflicting" && (
            <p className="mb-2 text-sm text-warning">
              The sources disagree. Ask a senior employee which one applies.
            </p>
          )}
          <Markdown
            citations={answer.sources.map((source) => source.citation_number)}
            onCitation={showSource}
          >
            {answer.content}
          </Markdown>
        </div>
      )}

      {answer.sources.length > 0 && (
        <section aria-label="Sources" className="px-4 pb-3">
          <ul className="flex flex-wrap gap-2">
            {answer.sources.map((source) => (
              <li key={source.citation_number} className="max-w-full">
                <button
                  type="button"
                  onClick={() => showSource(source.citation_number)}
                  className="flex max-w-full items-center gap-2 rounded-lg border bg-card px-2.5 py-1.5 text-left text-sm outline-none hover:border-ai/50 focus-visible:ring-3 focus-visible:ring-ring/50"
                >
                  <span className="font-semibold text-ai tabular-nums">
                    {source.citation_number}
                  </span>
                  {/* On phones the label goes below the title, which would be cut off early. */}
                  <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
                    <span className="max-w-full truncate">
                      {source.source_title}
                      {source.page_or_section && (
                        <span className="text-muted-foreground"> · {source.page_or_section}</span>
                      )}
                    </span>
                    {source.article_id && <ApprovedBadge />}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {!general && answer.general_explanation && (
        <GeneralExplanation text={answer.general_explanation} />
      )}

      {answer.clarifying_question && (
        <section
          aria-label="Question for you"
          className="mx-4 mb-3 rounded-lg border bg-card px-3 py-2 text-sm"
        >
          <p className="flex items-center gap-1.5 font-semibold">
            <MessageCircleQuestion aria-hidden className="size-4 text-ai" /> Question for you
          </p>
          <p className="mt-1">{answer.clarifying_question}</p>
        </section>
      )}

      {steps.length > 0 && (
        <section aria-label="Suggested next steps" className="px-4 pb-3 text-sm">
          <h3 className="font-semibold">Suggested next steps</h3>
          <ol className="mt-1 list-decimal space-y-0.5 pl-5">
            {steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </section>
      )}

      {answer.recommend_escalation && (
        <section
          aria-label="Mentor recommendation"
          className="mx-4 mb-3 rounded-lg border border-person/30 bg-person-soft px-3 py-2 text-sm"
        >
          <p className="flex items-center gap-1.5 font-semibold text-person">
            <LifeBuoy aria-hidden className="size-4" />
            {escalate ? "We recommend asking a mentor" : "The AI recommended a mentor review"}
          </p>
          {(answer.escalation_reasons ?? []).length > 0 && (
            <ul className="mt-1 list-disc space-y-0.5 pl-5">
              {answer.escalation_reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          )}
          {escalate && <div className="mt-2">{escalate}</div>}
        </section>
      )}

      <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-ai/15 px-4 py-2.5">
        <p className="max-w-prose flex-1 basis-64 text-xs text-muted-foreground">
          {originOf(answer)}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <CopyAnswer answer={answer} />
          {actions}
        </div>
      </footer>
      {feedback && <div className="border-t border-ai/15 px-4 py-2.5">{feedback}</div>}

      <SourcePanel
        sources={answer.sources}
        terms={question ? termsOf(question) : []}
        selected={selected}
        onClose={() => setSelected(null)}
        // Keyboard users continue where they were.
        onClosed={() => pressed.current?.focus({ preventScroll: true })}
      />
    </article>
  );
}

/** The title of a source where only text fits. An approved article is named as one. */
export function sourceName({ source_title, article_id }: Source): string {
  return article_id ? `${source_title} (${APPROVED_LABEL})` : source_title;
}

/** The answer as text, with its sources listed below, as a person would paste it. */
export function answerAsText(answer: Answer): string {
  const parts = [answer.content.trim()];
  if (answer.general_explanation) {
    parts.push(`General explanation (not from company documents):\n${answer.general_explanation}`);
  }
  if (answer.sources.length > 0) {
    const lines = answer.sources.map(
      (s) =>
        `[S${s.citation_number}] ${sourceName(s)}${s.page_or_section ? `, ${s.page_or_section}` : ""}`,
    );
    parts.push(`Sources:\n${lines.join("\n")}`);
  }
  return parts.join("\n\n");
}

function CopyAnswer({ answer }: { answer: Answer }) {
  return (
    <Button
      variant="ghost"
      size="sm"
      onClick={() => {
        navigator.clipboard
          ?.writeText(answerAsText(answer))
          .then(() => toast.success("Answer copied"))
          .catch(() => toast.error("The answer could not be copied."));
      }}
    >
      <Copy aria-hidden /> Copy answer
    </Button>
  );
}

/** General background, kept apart from company facts. It never has a source. */
function GeneralExplanation({ text }: { text: string }) {
  return (
    <section
      aria-label="General explanation"
      className="mx-4 my-3 rounded-lg border border-dashed border-ai/30 bg-card/60 px-3 py-2"
    >
      <p className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
        <Lightbulb aria-hidden className="size-3.5" /> General explanation, not from company
        documents
      </p>
      <Markdown>{text}</Markdown>
    </section>
  );
}

/** Names only the kinds of sources that are in the list. */
function panelText(sources: Source[]): string {
  const articles = sources.filter((source) => source.article_id).length;
  const kinds = [
    ...(articles < sources.length ? ["company documents"] : []),
    ...(articles > 0 ? ["approved articles"] : []),
  ];
  return `The passages from ${kinds.join(" and ")} that the AI used, word for word.`;
}

function SourcePanel({
  sources,
  terms,
  selected,
  onClose,
  onClosed,
}: {
  sources: Source[];
  terms: string[];
  selected: number | null;
  onClose: () => void;
  onClosed: () => void;
}) {
  return (
    <Sheet open={selected !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent
        className="w-full overflow-y-auto sm:max-w-md!"
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          onClosed();
        }}
      >
        <SheetHeader className="pb-0">
          <SheetTitle className="flex items-center gap-2">
            <FileSearch aria-hidden className="size-4 text-ai" /> Sources for this answer
          </SheetTitle>
          <SheetDescription>{panelText(sources)}</SheetDescription>
        </SheetHeader>
        <ol className="space-y-3 px-4 pb-6">
          {sources.map((source) => {
            const isSelected = source.citation_number === selected;
            return (
              <li
                key={source.citation_number}
                ref={(element) => {
                  if (isSelected) element?.scrollIntoView({ block: "nearest" });
                }}
                className={cn(
                  "rounded-lg border p-3",
                  isSelected ? "border-ai/50 bg-ai-soft" : "bg-card",
                )}
              >
                <p className="font-medium">
                  <span className="mr-2 text-ai tabular-nums">{source.citation_number}</span>
                  {source.source_title}
                </p>
                {source.page_or_section && (
                  <p className="text-xs text-muted-foreground">
                    <Marked text={source.page_or_section} terms={terms} />
                  </p>
                )}
                {source.article_id && <ApprovedBadge className="mt-1.5" />}
                {/* Not formatted: Markdown would change commands such as "cp *.conf /backup". */}
                <p className="mt-2 border-t pt-2 text-sm leading-relaxed wrap-break-word whitespace-pre-wrap">
                  <Marked text={source.excerpt} terms={terms} />
                </p>
                {source.article_id ? (
                  <Button asChild variant="outline" size="sm" className="mt-2">
                    <Link
                      href={`/articles/${source.article_id}`}
                      aria-label={`Open the article ${source.source_title}`}
                    >
                      <BookText aria-hidden /> Open article
                    </Link>
                  </Button>
                ) : (
                  source.source_id && (
                    <OpenDocument
                      sourceId={source.source_id}
                      title={source.source_title}
                      className="mt-2"
                    />
                  )
                )}
              </li>
            );
          })}
        </ol>
      </SheetContent>
    </Sheet>
  );
}

/** Text with the words of the question marked, so the reader sees why the passage was used. */
function Marked({ text, terms }: { text: string; terms: string[] }) {
  return markTerms(text, terms).map((part, index) =>
    part.marked ? (
      <mark key={index} className="rounded-sm bg-warning-soft px-0.5 text-foreground">
        {part.text}
      </mark>
    ) : (
      part.text
    ),
  );
}

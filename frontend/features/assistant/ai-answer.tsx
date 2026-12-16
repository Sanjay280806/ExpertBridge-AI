"use client";

import { Bot, FileSearch } from "lucide-react";
import { type ReactNode, useCallback, useRef, useState } from "react";

import { Markdown } from "@/components/markdown";
import { Badge } from "@/components/ui/badge";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { SharedContext, Source } from "@/types/api";

type Answer = NonNullable<SharedContext["answer"]>;

/** Says who wrote the text, because "not enough evidence" is a fixed text and not from the AI. */
function originOf({ evidence_status, model_asked }: Answer): string {
  if (evidence_status === "supported") return "AI-generated; verify important guidance.";
  if (model_asked === null) return "Standard text, not written by the AI.";
  return model_asked
    ? "Standard text, not written by the AI. The AI model read the closest passages but gave no answer with a valid source."
    : "Standard text, not written by the AI. No approved document fits this question, so the AI model was not asked.";
}

/** An AI answer, always labelled as one. Also used on tickets, next to human replies. */
export function AIAnswer({ answer, actions }: { answer: Answer; actions?: ReactNode }) {
  const [selected, setSelected] = useState<number | null>(null);
  const pressed = useRef<HTMLElement | null>(null);
  const showSource = useCallback((number: number) => {
    pressed.current = document.activeElement as HTMLElement | null;
    setSelected(number);
  }, []);
  const insufficient = answer.evidence_status !== "supported";
  const label = insufficient ? "AI assistant" : "AI answer";

  return (
    <article aria-label={label} className="rounded-xl border border-ai/20 bg-ai-soft">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 pt-3 text-sm">
        <span className="flex items-center gap-1.5 font-semibold text-ai">
          <Bot aria-hidden className="size-4" /> {label}
        </span>
        {answer.simulated && <Badge variant="outline">Simulated</Badge>}
        {insufficient && (
          <Badge className="bg-warning-soft text-warning">Not enough evidence</Badge>
        )}
        <time dateTime={answer.created_at} className="ml-auto text-xs text-muted-foreground">
          {formatDateTime(answer.created_at)}
        </time>
      </header>

      <div className="px-4 py-3">
        <Markdown
          citations={answer.sources.map((source) => source.citation_number)}
          onCitation={showSource}
        >
          {answer.content}
        </Markdown>
      </div>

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
                  <span className="truncate">
                    {source.source_title}
                    {source.page_or_section && (
                      <span className="text-muted-foreground"> · {source.page_or_section}</span>
                    )}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-ai/15 px-4 py-2.5">
        <p className="max-w-prose flex-1 basis-64 text-xs text-muted-foreground">
          {originOf(answer)}
        </p>
        {actions}
      </footer>

      <SourcePanel
        sources={answer.sources}
        selected={selected}
        onClose={() => setSelected(null)}
        // Keyboard users continue where they were.
        onClosed={() => pressed.current?.focus({ preventScroll: true })}
      />
    </article>
  );
}

function SourcePanel({
  sources,
  selected,
  onClose,
  onClosed,
}: {
  sources: Source[];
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
          <SheetDescription>
            The passages from company documents that the AI used, word for word.
          </SheetDescription>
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
                  <p className="text-xs text-muted-foreground">{source.page_or_section}</p>
                )}
                {/* Not formatted: Markdown would change commands such as "cp *.conf /backup". */}
                <p className="mt-2 border-t pt-2 text-sm leading-relaxed wrap-break-word whitespace-pre-wrap">
                  {source.excerpt}
                </p>
              </li>
            );
          })}
        </ol>
      </SheetContent>
    </Sheet>
  );
}

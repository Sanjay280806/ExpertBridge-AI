import { BookPlus, BookText } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import type { Ticket } from "@/types/api";

import { ApprovedBadge, ArticleStatusBadge } from "./shared";

/** Beside the resolution: the article written from this ticket, or the way to write one. */
export function TicketArticle({ ticket }: { ticket: Ticket }) {
  const { article, article_owner } = ticket;
  const canPropose = ticket.allowed_actions.includes("propose_article");
  if (!article && !article_owner && !canPropose) return null;
  return (
    <section
      aria-labelledby="ticket-article"
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4"
    >
      <div className="min-w-0 flex-1 basis-64">
        <h2 id="ticket-article" className="flex items-center gap-1.5 font-semibold">
          <BookText aria-hidden className="size-4" /> Knowledge article
        </h2>
        {article ? (
          <p className="mt-1">
            <Link
              href={`/articles/${article.id}`}
              className="font-medium wrap-break-word text-primary underline underline-offset-3"
            >
              {article.title}
            </Link>
          </p>
        ) : article_owner ? (
          <p className="text-sm text-muted-foreground">
            There is already an article from this ticket, but it is not open to you. Ask{" "}
            {article_owner.name} about it. While it is a draft, or after it was rejected, its owner
            can pass it on to you.
          </p>
        ) : (
          <p className="text-sm text-muted-foreground">
            Can this solution help other employees? Write it up as an article. A reviewer checks it
            before anyone else, or the AI, can use it.
          </p>
        )}
      </div>
      {article &&
        (article.status === "approved" ? (
          <ApprovedBadge />
        ) : (
          <ArticleStatusBadge status={article.status} />
        ))}
      {!article && canPropose && (
        <Button asChild variant="outline">
          <Link href={`/articles/new?ticket=${ticket.id}`}>
            <BookPlus aria-hidden /> Propose article
          </Link>
        </Button>
      )}
    </section>
  );
}

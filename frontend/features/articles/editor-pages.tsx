"use client";

import { BookText, SearchX, TicketCheck } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/session";
import { isNotFound } from "@/lib/api";
import type { Article, ArticleAction, Ticket } from "@/types/api";

import { ArticleEditor } from "./article-editor";
import { EMPTY, valuesOf } from "./article-form";
import { ArticleNotAvailable } from "./article-view";
import { articleFromTicket } from "./from-ticket";
import { useArticle, useSourceTicket } from "./queries";
import { ReviewNote } from "./shared";

// Editors that start from a ticket or an article take a fresh copy and then stay open, whatever is
// read later. The first save, for example, gives the ticket an article, and the typed text must not
// disappear.

const TICKET_TITLE = "Propose an article";
const EDIT_TITLE = "Edit article";
/** An approved article is not edited itself: the same page then writes a new version. */
const EDITS: ArticleAction[] = ["edit", "new_version"];

export function NewArticleView({ ticketId }: { ticketId?: string }) {
  return ticketId ? <ArticleFromTicket ticketId={ticketId} /> : <EmptyArticle />;
}

function EmptyArticle() {
  const { permissions } = useCurrentUser();
  return (
    <>
      <PageHeader
        title="New article"
        description={
          <>
            Write down a solution that helps other employees. A reviewer checks it before anyone
            else, or the AI, can use it.
            {permissions.includes("tickets.work") &&
              " To start from a ticket that you resolved, open the ticket and choose “Propose article”."}
          </>
        }
      />
      <ArticleEditor start={EMPTY} backHref="/articles" />
    </>
  );
}

function mayPropose({ article, allowed_actions }: Ticket): boolean {
  return !article && allowed_actions.includes("propose_article");
}

function ArticleFromTicket({ ticketId }: { ticketId: string }) {
  const ticket = useSourceTicket(ticketId);
  const [start, setStart] = useState<Ticket | null>(null);
  const loaded = ticket.isFetchedAfterMount && ticket.isSuccess ? ticket.data : null;
  if (!start && loaded && mayPropose(loaded)) setStart(loaded);

  if (start) {
    return (
      <>
        <PageHeader
          title={TICKET_TITLE}
          description={`${start.tags.length > 0 ? "The title and the tags are" : "The title is"} in the employee’s own words, and the text is your solution. Rewrite everything so that it helps people who do not know the ticket, and check it for names and customers.`}
        />
        <ArticleEditor
          start={articleFromTicket(start)}
          ticket={ticket.data ?? start}
          backHref={`/tickets/${start.id}`}
        />
      </>
    );
  }

  let content: ReactNode;
  if (isNotFound(ticket.error)) {
    content = (
      <EmptyState
        icon={SearchX}
        title="This ticket was not found"
        action={<BackTo href="/articles">Go to the knowledge base</BackTo>}
      >
        It does not exist, or it is not available to you. Open a ticket that you resolved and choose
        “Propose article”.
      </EmptyState>
    );
  } else if (!ticket.isFetchedAfterMount) {
    content = <LoadingRows rows={4} />;
  } else if (!loaded) {
    content = <ErrorState error={ticket.error} onRetry={() => ticket.refetch()} />;
  } else if (loaded.article) {
    content = (
      <EmptyState
        icon={BookText}
        title="This ticket already has an article"
        action={
          <div className="flex flex-wrap justify-center gap-2">
            <BackTo href={`/articles/${loaded.article.id}`}>Open the article</BackTo>
            <BackTo href={`/tickets/${loaded.id}`}>Back to the ticket</BackTo>
          </div>
        }
      >
        Each ticket has at most one article. This one is “{loaded.article.title}”.
      </EmptyState>
    );
  } else if (loaded.article_owner) {
    content = (
      <EmptyState
        icon={BookText}
        title="This ticket already has an article"
        action={<BackTo href={`/tickets/${loaded.id}`}>Back to the ticket</BackTo>}
      >
        It is not open to you. Ask {loaded.article_owner.name} about it. While it is a draft, or
        after it was rejected, its owner can pass it on to you.
      </EmptyState>
    );
  } else {
    content = (
      <EmptyState
        icon={TicketCheck}
        title="You cannot write an article from this ticket"
        action={<BackTo href={`/tickets/${loaded.id}`}>Back to the ticket</BackTo>}
      >
        Only its senior mentor can, and only after the ticket is resolved.
      </EmptyState>
    );
  }
  return (
    <>
      <PageHeader title={TICKET_TITLE} />
      {content}
    </>
  );
}

export function EditArticleView({ id }: { id: string }) {
  const article = useArticle(id);
  const [start, setStart] = useState<Article | null>(null);
  const loaded = article.isFetchedAfterMount && article.isSuccess ? article.data : null;
  if (!start && loaded?.allowed_actions.some((action) => EDITS.includes(action))) setStart(loaded);

  if (start?.status === "approved") {
    return (
      <>
        <PageHeader
          title="New version"
          description="Readers and the AI keep the approved text until a reviewer approves your new version."
        />
        <ArticleEditor start={valuesOf(start)} versionOf={start} backHref={`/articles/${id}`} />
      </>
    );
  }
  if (start) {
    return (
      <>
        <PageHeader title={EDIT_TITLE} />
        {(start.changes_requested || start.status === "rejected") && start.reviews[0] && (
          <section aria-label="What the reviewer wrote" className="mb-6 max-w-3xl">
            <ReviewNote review={start.reviews[0]} />
          </section>
        )}
        <ArticleEditor start={valuesOf(start)} article={start} backHref={`/articles/${id}`} />
      </>
    );
  }
  if (isNotFound(article.error)) return <ArticleNotAvailable />;
  return (
    <>
      <PageHeader title={EDIT_TITLE} />
      {!article.isFetchedAfterMount ? (
        <LoadingRows rows={4} />
      ) : !loaded ? (
        <ErrorState error={article.error} onRetry={() => article.refetch()} />
      ) : (
        <EmptyState
          icon={BookText}
          title="You cannot change this article now"
          action={<BackTo href={`/articles/${id}`}>Back to the article</BackTo>}
        >
          Only its author and its owner can change it, and not while a reviewer reads it. An
          approved article has at most one new version at a time.
        </EmptyState>
      )}
    </>
  );
}

function BackTo({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Button asChild variant="outline">
      <Link href={href}>{children}</Link>
    </Button>
  );
}

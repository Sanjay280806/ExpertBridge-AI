import Link from "next/link";
import type { ReactNode } from "react";

import { ErrorState } from "@/components/states";
import { ApiError, errorMessage } from "@/lib/api";
import type { Article, Ticket } from "@/types/api";

// The text stays in the editor after every problem. These say what happened to it, and where to go.

type SaveProblemProps = {
  error: unknown;
  /** The article that could not be changed. Without it, a new one could not be written. */
  saved?: Article;
  /** The approved article of a new version that could not be written. */
  versionOf?: Article;
  /** The ticket of a new article, as it is now. */
  ticket?: Ticket;
};

export function SaveProblem({ error, saved, versionOf, ticket }: SaveProblemProps) {
  const code = error instanceof ApiError ? error.code : null;
  const changed = saved ?? versionOf;
  if (code === "ARTICLE_EXISTS") return <ArticleExists ticket={ticket} />;
  // Also after a save whose answer was lost: the new version is there, but this page never heard.
  if (code === "VERSION_EXISTS" && versionOf) {
    return (
      <Problem title="This text was not saved.">
        {errorMessage(error)} Open{" "}
        <NewTab href={`/articles/${versionOf.id}`}>the approved article</NewTab> to find it, and
        copy there what you still need from here.
      </Problem>
    );
  }
  if (code === "ARTICLE_CHANGED" && changed) {
    return (
      <Problem title="Somebody changed this article after you opened it, so your text was not saved.">
        Open <NewTab href={`/articles/${changed.id}`}>the article as it is now</NewTab> and copy
        there what you still need from here.
      </Problem>
    );
  }
  // A ticket has at most one article, but nothing stops a second one without a ticket.
  if (code === "UNREACHABLE" && !changed && !ticket) {
    return (
      <Problem title={errorMessage(error)}>
        The article may have been saved all the same. Look at{" "}
        <NewTab href="/articles?view=mine">your articles</NewTab> before you save again, so that you
        do not write it twice.
      </Problem>
    );
  }
  return <ErrorState error={error} />;
}

/** Also after a save whose answer was lost: the article is there, but this page never heard of it. */
function ArticleExists({ ticket }: { ticket?: Ticket }) {
  return (
    <Problem title="This ticket already has an article, so this text was not saved.">
      {ticket?.article ? (
        <>
          Open <NewTab href={`/articles/${ticket.article.id}`}>{ticket.article.title}</NewTab> and
          copy there what you still need from here.
        </>
      ) : ticket?.article_owner ? (
        <>
          It is not open to you. Ask {ticket.article_owner.name} about it, and copy your text if you
          still need it.
        </>
      ) : (
        "It is not open to you. Copy your text if you still need it."
      )}
    </Problem>
  );
}

/** The article is saved, but this page does not know that the reviewers got it. */
export function SubmitProblem({ error, saved }: { error: unknown; saved: Article }) {
  const code = error instanceof ApiError ? error.code : null;
  if (code === "ARTICLE_CHANGED") {
    return (
      <Problem title="Somebody changed this article after you opened it, so it was not sent for review.">
        Read <NewTab href={`/articles/${saved.id}`}>the article as it is now</NewTab>. You can send
        it for review there.
      </Problem>
    );
  }
  let title = "Your draft is saved, but it was not sent for review.";
  // A rejected article becomes a draft with the first change, and without one it is never sent.
  if (saved.status === "rejected") title = "The article was not sent for review.";
  else if (code === "UNREACHABLE") {
    title = "Your draft is saved, but we do not know whether it was sent for review.";
  } else if (code === "INVALID_ARTICLE_STATUS") {
    // Also after a submission whose answer was lost.
    title = "This article is no longer a draft, so it was not sent again.";
  }
  return (
    <Problem title={title}>
      {errorMessage(error)}
      <span className="mt-1 block">
        Try again here, or{" "}
        <Link
          href={`/articles/${saved.id}`}
          className="font-medium text-primary underline underline-offset-3"
        >
          open the saved article
        </Link>
        .
      </span>
    </Problem>
  );
}

function Problem({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm"
    >
      <p className="font-medium">{title}</p>
      <p>{children}</p>
    </div>
  );
}

/** A new tab, because this one still holds the text. */
function NewTab({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link
      href={href}
      target="_blank"
      className="font-medium wrap-break-word text-primary underline underline-offset-3"
    >
      {children} <span className="sr-only">(in a new tab)</span>
    </Link>
  );
}

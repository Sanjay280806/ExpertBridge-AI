"use client";

import {
  ArrowLeft,
  CircleAlert,
  CircleCheck,
  LoaderCircle,
  type LucideIcon,
  MessageSquareWarning,
  Pencil,
  RotateCw,
  SearchX,
  Send,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { memo, type ReactNode, useEffect, useState } from "react";

import { Markdown } from "@/components/markdown";
import { EmptyState, ErrorState, LoadingRows } from "@/components/states";
import { Button } from "@/components/ui/button";
import { UnsentField } from "@/components/unsent-field";
import { useCurrentUser } from "@/features/auth/session";
import { OpenDocument } from "@/features/knowledge/open-document";
import { isNotFound } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type {
  Article,
  ArticleAction,
  ArticleLink,
  ArticleReview,
  ArticleStatus,
  RelatedDocument,
} from "@/types/api";

import { ArchiveDialog, RestoreDialog } from "./archive-dialogs";
import { OpenReports, UsageAndRatings } from "./article-quality";
import { listLink } from "./list-address";
import { useArticle, useCountView, useRetryIndexing, useSubmitArticle } from "./queries";
import { ReaderFeedback } from "./reader-feedback";
import { forReaders, writersOf } from "./readers";
import { REFUSED_ID, ReviewCard } from "./review-card";
import { ApprovedBadge, ArticleStatusBadge, ReviewNote } from "./shared";
import { NewVersionNote, NextVersion, VersionHistory } from "./version-history";

export function ArticleView({ id }: { id: string }) {
  return <ArticlePage key={id} id={id} />;
}

function ArticlePage({ id }: { id: string }) {
  const router = useRouter();
  // An approved new version becomes the text of its article, which has another ID.
  const [shownId, setShownId] = useState(id);
  const article = useArticle(shownId);
  useCountView(article.data);
  // A reviewer's reason. Kept here, because the page reads the article again by itself: the review
  // part, or the whole article, can disappear while the reviewer is typing.
  const [reason, setReason] = useState("");
  // Who changes the article now. It is a draft again, which the reviewer cannot open any more.
  const [sentBackTo, setSentBackTo] = useState("");
  if (sentBackTo) return <SentBack writers={sentBackTo} />;
  if (isNotFound(article.error)) {
    return <ArticleNotAvailable>{reason && <UnsentReason text={reason} />}</ArticleNotAvailable>;
  }
  if (article.isPending) return <LoadingRows rows={4} />;
  if (!article.data) return <ErrorState error={article.error} onRetry={() => article.refetch()} />;
  return (
    <ArticleDetails
      article={article.data}
      reason={reason}
      onReason={setReason}
      onSentBack={setSentBackTo}
      onReplaced={(articleId) => {
        setShownId(articleId);
        router.replace(`/articles/${articleId}`);
      }}
    />
  );
}

function SentBack({ writers }: { writers: string }) {
  return (
    <div className="mx-auto max-w-lg pt-12">
      <h1 className="sr-only">Changes requested</h1>
      <EmptyState
        icon={MessageSquareWarning}
        title="You asked for changes"
        action={
          <Button asChild variant="outline">
            <Link href="/articles">
              <ArrowLeft aria-hidden /> Go to the knowledge base
            </Link>
          </Button>
        }
      >
        {writers} can read your comments and change the article. You can open it again when it is
        sent for review again.
      </EmptyState>
    </div>
  );
}

function UnsentReason({ text }: { text: string }) {
  return (
    <UnsentField label="Your reason was not sent" text={text}>
      The article no longer waits for your decision. Copy your text if you still need it.
    </UnsentField>
  );
}

/** The same text for an article that does not exist and for one that is not open to the reader. */
export function ArticleNotAvailable({ children }: { children?: ReactNode }) {
  return (
    <div className="mx-auto max-w-lg space-y-6 pt-12">
      <h1 className="sr-only">Article not available</h1>
      <EmptyState
        icon={SearchX}
        title="This article is not available to you"
        action={
          <Button asChild variant="outline">
            <Link href="/articles">
              <ArrowLeft aria-hidden /> Go to the knowledge base
            </Link>
          </Button>
        }
      >
        It does not exist, is no longer in use, or is not shared with you.
      </EmptyState>
      {children}
    </div>
  );
}

/** Not formatted again with every letter that a reviewer types. */
const ArticleText = memo(function ArticleText({ text }: { text: string }) {
  return <Markdown article>{text}</Markdown>;
});

type DetailsProps = {
  article: Article;
  reason: string;
  onReason: (reason: string) => void;
  onSentBack: (writers: string) => void;
  onReplaced: (articleId: string) => void;
};

function ArticleDetails({ article, reason, onReason, onSentBack, onReplaced }: DetailsProps) {
  const user = useCurrentUser();
  // An owner can do the same as the author, so the page speaks to both in the same way.
  const isWriter = [article.author.id, article.owner.id].includes(user.id);
  const isReviewer = user.permissions.includes("articles.review");
  // Knowledge managers archive and restore articles.
  const looksAfter = isWriter || isReviewer || user.permissions.includes("knowledge.manage");
  const isApproved = article.status === "approved";
  // Kept here, because the review part disappears when somebody else decided first.
  const [refused, setRefused] = useState("");
  useEffect(() => {
    if (refused) document.getElementById(REFUSED_ID)?.focus();
  }, [refused]);
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_17rem]">
      <article aria-labelledby="article-title" className="min-w-0 space-y-6">
        <header>
          <p className="text-sm text-muted-foreground">
            Knowledge article{article.version > 1 && `, version ${article.version}`}
          </p>
          <h1
            id="article-title"
            className="mt-0.5 text-2xl font-semibold tracking-tight wrap-break-word"
          >
            {article.title}
          </h1>
          <p className="mt-2 wrap-break-word whitespace-pre-wrap text-muted-foreground">
            {article.summary}
          </p>
          <p className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted-foreground">
            {isApproved ? (
              <ApprovedBadge />
            ) : (
              <ArticleStatusBadge status={article.status} isSentBack={article.changes_requested} />
            )}
            {isApproved && article.published_at && (
              <span>
                {formatDateTime(article.published_at)}
                {article.approved_by && ` by ${article.approved_by.name}`}
              </span>
            )}
          </p>
        </header>

        <NewVersionNote article={article} />
        {looksAfter && <Progress article={article} isWriter={isWriter} />}
        <NextVersion article={article} />
        <OpenReports article={article} />
        {article.reviews.length > 0 && <Reviews reviews={article.reviews} />}

        <div className="rounded-xl border bg-card p-4 sm:p-6">
          <ArticleText text={article.body_markdown} />
        </div>
        {article.related_documents.length > 0 && (
          <DocumentList documents={article.related_documents} />
        )}
        {article.related_articles.length > 0 && (
          <RelatedArticles articles={article.related_articles} />
        )}
        <ReaderFeedback article={article} />
        {article.published_at && <VersionHistory article={article} />}
        {isReviewer && (
          <details className="rounded-xl border bg-card px-4 py-3 text-sm">
            <summary className="cursor-pointer font-medium">Text as written</summary>
            <p className="mt-2 text-muted-foreground">
              The AI reads exactly this text. Above, formatting hides small parts of it, such as the
              address behind a link.
            </p>
            <pre className="mt-2 font-mono text-[0.82rem] leading-relaxed wrap-break-word whitespace-pre-wrap">
              {article.body_markdown}
            </pre>
          </details>
        )}
      </article>

      {/* After the text on phones, so reviewers read the article before they decide. */}
      <aside className="space-y-4 lg:sticky lg:top-8">
        {refused && (
          <div
            id={REFUSED_ID}
            role="alert"
            tabIndex={-1}
            className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <CircleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-destructive" />
            <div className="min-w-0">
              <p className="font-medium">Your decision was not saved. {refused}</p>
              <p>The article was loaded again, so you see it as it is now.</p>
            </div>
          </div>
        )}
        {article.allowed_actions.includes("review") ? (
          <ReviewCard
            article={article}
            onRefused={setRefused}
            onSentBack={() => onSentBack(writersOf(article))}
            onReplaced={onReplaced}
            reason={reason}
            onReason={onReason}
          />
        ) : (
          reason && <UnsentReason text={reason} />
        )}
        <ArticleActions article={article} />
        <Facts article={article} />
        {article.quality && <UsageAndRatings quality={article.quality} />}
      </aside>
    </div>
  );
}

// Until then, only the people who look after this text can open it.
const FROM: Record<ArticleStatus, string> = {
  draft: ", once it is approved",
  pending_review: ", once it is approved",
  rejected: ", once it is approved",
  approved: "",
  archived: ", once it is restored",
};

function Facts({ article }: { article: Article }) {
  const { author, owner, source_ticket, category, tags } = article;
  const from = FROM[article.status];
  return (
    <dl className="grid grid-cols-2 gap-4 rounded-xl border bg-card p-4 text-sm lg:grid-cols-1">
      <Fact label="Who it is for">
        {forReaders(article.access, {
          everyone: `Everyone in the company${from}`,
          nobody: "Nobody is chosen",
          some: (readers) => `Only ${readers}${from}`,
        })}
      </Fact>
      <Fact label="Category">
        {category ? (
          <TopicLink href={listLink({ category: category.id })}>{category.name}</TopicLink>
        ) : (
          "Not chosen"
        )}
      </Fact>
      {tags.length > 0 && (
        <Fact label="Tags">
          <span className="flex flex-wrap gap-x-2">
            {tags.map((tag) => (
              <TopicLink key={tag} href={listLink({ tag })}>
                #{tag}
              </TopicLink>
            ))}
          </span>
        </Fact>
      )}
      {author.id === owner.id ? (
        <Fact label="Author and owner">{author.name}</Fact>
      ) : (
        <>
          <Fact label="Author">{author.name}</Fact>
          <Fact label="Owner">{owner.name}</Fact>
        </>
      )}
      <Fact label="Last changed">{formatDateTime(article.updated_at)}</Fact>
      {source_ticket && (
        <Fact label="Written from">
          <TopicLink href={`/tickets/${source_ticket.id}`}>
            Ticket {source_ticket.ticket_number}
          </TopicLink>
        </Fact>
      )}
    </dl>
  );
}

function TopicLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className="font-medium text-primary underline underline-offset-3">
      {children}
    </Link>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="mb-0.5 text-xs text-muted-foreground">{label}</dt>
      <dd className="wrap-break-word">{children}</dd>
    </div>
  );
}

/** Where the article is on its way to readers and the AI, for the people who look after it. */
function Progress({ article, isWriter }: { article: Article; isWriter: boolean }) {
  const text: Record<ArticleStatus, string> = {
    draft: article.changes_requested
      ? "A reviewer asked for changes. Read the comments below, change the article and submit it again."
      : "This is a draft. Other employees and the AI cannot use it. Submit it when it is ready.",
    // Nobody decides about an article that they wrote, own or changed (D16).
    pending_review: article.allowed_actions.includes("review")
      ? "Waiting for a decision. Until it is approved, other employees and the AI cannot use it."
      : "A reviewer other than you reads it now. Until it is approved, other employees and the AI cannot use it.",
    approved: forReaders(article.access, {
      everyone: "Everyone in the company can read this article.",
      nobody:
        "Nobody is chosen to read this article, so the AI does not use it. Only its author, its owner and reviewers can open it.",
      some: (readers) =>
        `This article is for ${readers}. The AI uses it only in answers for them. Its author, its owner and reviewers can open it too.`,
    }),
    rejected: isWriter
      ? "A reviewer rejected this article, so other employees and the AI cannot use it. Read the reason, change the article and submit it again."
      : "This article was rejected, so other employees and the AI cannot use it.",
    archived: `This article is archived, so other employees and the AI no longer use it. ${
      article.allowed_actions.includes("restore")
        ? "You can restore it."
        : "A reviewer or an administrator can restore it."
    }`,
  };
  return (
    <section
      role="status"
      aria-label="Status of the article"
      className="space-y-2 rounded-xl border bg-card p-4 text-sm"
    >
      <p>{text[article.status]}</p>
      {article.search_state && <SearchProgress article={article} state={article.search_state} />}
    </section>
  );
}

type SearchState = NonNullable<Article["search_state"]>;

const SEARCH: Record<SearchState, { label: string; icon: LucideIcon; className: string }> = {
  ready: { label: "The AI can use this article", icon: CircleCheck, className: "text-success" },
  preparing: { label: "Being prepared for the AI", icon: LoaderCircle, className: "text-ai" },
  failed: { label: "Could not be prepared", icon: CircleAlert, className: "text-destructive" },
};

function SearchProgress({ article, state }: { article: Article; state: SearchState }) {
  const retry = useRetryIndexing(article.id);
  const canRetry = article.allowed_actions.includes("retry_indexing");
  const { label, icon: Icon, className } = SEARCH[state];
  return (
    <div className="space-y-2">
      <p className={cn("flex items-center gap-1.5 font-medium", className)}>
        <Icon aria-hidden className={cn("size-4", state === "preparing" && "animate-spin")} />
        {label}
      </p>
      {state === "preparing" && (
        <p className="text-muted-foreground">
          The AI can use it in a moment. You do not have to load this page again.
        </p>
      )}
      {state === "failed" && (
        <p className="text-muted-foreground">
          The AI cannot use the article yet. {!canRetry && "A reviewer can try it again."}
        </p>
      )}
      {canRetry && (
        <Button
          variant="outline"
          size="sm"
          disabled={retry.isPending}
          onClick={() => retry.mutate()}
        >
          <RotateCw aria-hidden /> {retry.isPending ? "Starting…" : "Try again"}
        </Button>
      )}
    </div>
  );
}

/** The API leaves out the documents that the reader may not open. */
function DocumentList({ documents }: { documents: RelatedDocument[] }) {
  return (
    <section aria-labelledby="article-documents" className="space-y-2">
      <h2 id="article-documents" className="font-semibold">
        Related documents
      </h2>
      <ul className="divide-y rounded-xl border bg-card">
        {documents.map(({ id, title }) => (
          <li key={id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5 text-sm">
            <span className="min-w-0 flex-1 basis-48 wrap-break-word">{title}</span>
            <OpenDocument sourceId={id} title={title} />
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The API only names approved articles that the reader may open. */
function RelatedArticles({ articles }: { articles: ArticleLink[] }) {
  return (
    <section aria-labelledby="related-articles" className="space-y-2">
      <h2 id="related-articles" className="font-semibold">
        Related articles
      </h2>
      <ul className="divide-y rounded-xl border bg-card">
        {articles.map(({ id, title }) => (
          <li key={id}>
            <Link
              href={`/articles/${id}`}
              className="block rounded-xl px-4 py-2.5 text-sm font-medium wrap-break-word outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              {title}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Every decision is kept, newest first. */
function Reviews({ reviews }: { reviews: ArticleReview[] }) {
  return (
    <section aria-labelledby="article-reviews" className="space-y-2">
      <h2 id="article-reviews" className="font-semibold">
        Review history
      </h2>
      <ol className="space-y-2">
        {reviews.map((review) => (
          <li key={review.id}>
            <ReviewNote review={review} />
          </li>
        ))}
      </ol>
    </section>
  );
}

function ArticleActions({ article }: { article: Article }) {
  const submit = useSubmitArticle();
  const can = (action: ArticleAction) => article.allowed_actions.includes(action);
  const canEdit = can("edit");
  const canSubmit = can("submit");
  const canRevise = can("new_version");
  if (!canEdit && !canSubmit && !canRevise && !can("archive") && !can("restore")) return null;
  return (
    <div role="group" aria-label="Article actions" className="flex flex-col gap-2">
      {canSubmit && (
        <Button disabled={submit.isPending} onClick={() => submit.mutate(article)}>
          <Send aria-hidden /> {submit.isPending ? "Sending…" : "Submit for review"}
        </Button>
      )}
      {(canEdit || canRevise) && (
        <Button asChild variant="outline">
          <Link href={`/articles/${article.id}/edit`}>
            <Pencil aria-hidden /> {canRevise ? "Write a new version" : "Edit"}
          </Link>
        </Button>
      )}
      {can("archive") && <ArchiveDialog article={article} />}
      {can("restore") && <RestoreDialog article={article} />}
      {submit.error ? <ErrorState error={submit.error} /> : null}
    </div>
  );
}

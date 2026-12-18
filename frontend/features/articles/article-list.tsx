"use client";

import { Archive, BookText, Flag, Inbox, type LucideIcon, Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader, Pager } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useCurrentUser } from "@/features/auth/session";
import { formatDateTime } from "@/lib/format";
import type { ArticleListItem, Permission } from "@/types/api";

import { KnowledgeBase } from "./knowledge-base";
import { changeListAddress, useListAddress } from "./list-address";
import { type ArticleListName, ARTICLES_PER_PAGE, useArticles } from "./queries";
import { forReaders } from "./readers";
import { ArticleStatusBadge } from "./shared";

type List = {
  permission: Permission;
  tab: string;
  label: string;
  /** Shows how many there are in the tab, because somebody has to do something about them. */
  isCounted?: boolean;
};

const LISTS: Record<ArticleListName, List> = {
  mine: { permission: "articles.propose", tab: "My articles", label: "My articles" },
  review: {
    permission: "articles.review",
    tab: "To review",
    label: "Articles to review",
    isCounted: true,
  },
  reported: {
    permission: "articles.review",
    tab: "Reported",
    label: "Reported articles",
    isCounted: true,
  },
  archived: { permission: "knowledge.manage", tab: "Archived", label: "Archived articles" },
};

/** Everybody can browse the approved articles. Other lists are for the people who look after them. */
export function ArticleListView() {
  const { permissions } = useCurrentUser();
  const canWrite = permissions.includes("articles.propose");
  const lists = (Object.keys(LISTS) as ArticleListName[]).filter((name) =>
    permissions.includes(LISTS[name].permission),
  );
  const asked = useListAddress()("view");
  const view = lists.find((name) => name === asked) ?? BROWSE;
  return (
    <>
      <PageHeader
        title="Knowledge base"
        description="Solutions that colleagues wrote and a reviewer approved. The AI uses them in its answers too."
        action={
          canWrite && (
            <Button asChild>
              <Link href="/articles/new">
                <Plus aria-hidden /> New article
              </Link>
            </Button>
          )
        }
      />
      {lists.length > 0 ? (
        <Tabs value={view} onValueChange={open}>
          {/* Scrolls sideways on a phone, where five tabs do not fit. */}
          <div className="-mx-4 overflow-x-auto px-4 py-1 sm:mx-0 sm:px-0">
            <TabsList aria-label="Which articles">
              <TabsTrigger value={BROWSE}>Approved articles</TabsTrigger>
              {lists.map((name) => (
                <TabsTrigger key={name} value={name}>
                  {LISTS[name].tab}
                  {LISTS[name].isCounted && <Waiting view={name} />}
                </TabsTrigger>
              ))}
            </TabsList>
          </div>
          <TabsContent value={BROWSE}>
            <KnowledgeBase />
          </TabsContent>
          {lists.map((name) => (
            <TabsContent key={name} value={name}>
              <ArticleList view={name} />
            </TabsContent>
          ))}
        </Tabs>
      ) : (
        <KnowledgeBase />
      )}
    </>
  );
}

function Waiting({ view }: { view: ArticleListName }) {
  const total = useArticles(view, 0).data?.total;
  return total ? ` (${total})` : null;
}

const BROWSE = "published";

/** The filters belong to the approved articles, so they do not stay for another list. */
function open(view: string) {
  const next = view === BROWSE ? "" : view;
  changeListAddress({ view: next, search: "", category: "", tag: "", sort: "", page: "" });
}

function ArticleList({ view }: { view: ArticleListName }) {
  const [offset, setOffset] = useState(0);
  const articles = useArticles(view, offset);

  if (articles.isPending) return <LoadingRows />;
  // When only a refresh fails, the last list stays.
  if (!articles.data) {
    return <ErrorState error={articles.error} onRetry={() => articles.refetch()} />;
  }
  const { items, total } = articles.data;
  if (total === 0) return view === "mine" ? <NoneWritten /> : <Nothing {...NOTHING[view]} />;
  return (
    <>
      <ul aria-label={LISTS[view].label} className="divide-y rounded-xl border bg-card">
        {items.map((article) => (
          <ArticleRow key={article.id} article={article} isQueue={view === "review"} />
        ))}
      </ul>
      <Pager offset={offset} limit={ARTICLES_PER_PAGE} total={total} onChange={setOffset} />
    </>
  );
}

/** `isQueue`: in a list of articles that wait for a review. */
export function ArticleRow({ article, isQueue }: { article: ArticleListItem; isQueue: boolean }) {
  const { author, owner, open_flags: reports } = article;
  const changed = formatDateTime(article.updated_at);
  const facts = [
    reports && (reports === 1 ? "1 open report" : `${reports} open reports`),
    article.is_new_version && `New version ${article.version} of an approved article`,
    `by ${author.name}`,
    owner.id !== author.id && `owner ${owner.name}`,
    article.category?.name,
    forReaders<string | null>(article.access, {
      everyone: null,
      nobody: "for nobody yet",
      some: (readers) => `only for ${readers}`,
    }),
    // Nobody changes an article while it waits, so this is when it was sent.
    isQueue ? `waiting since ${changed}` : `created ${formatDateTime(article.created_at)}`,
    !isQueue &&
      (article.published_at
        ? `approved ${formatDateTime(article.published_at)}`
        : `changed ${changed}`),
  ];
  return (
    <li>
      <Link
        href={`/articles/${article.id}`}
        className="flex flex-wrap items-center gap-x-4 gap-y-1.5 rounded-xl px-4 py-3 outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <span className="min-w-0 flex-1 basis-64">
          <span className="block truncate font-medium">{article.title}</span>
          <span className="block truncate text-sm">{article.summary}</span>
          <span className="block text-xs text-muted-foreground first-letter:uppercase">
            {facts.filter(Boolean).join(" · ")}
          </span>
          {isQueue && !article.can_review && (
            <span className="mt-0.5 block text-xs font-medium">
              You wrote, own or changed this article, so another reviewer decides.
            </span>
          )}
        </span>
        <ArticleStatusBadge status={article.status} isSentBack={article.changes_requested} />
      </Link>
    </li>
  );
}

function NoneWritten() {
  const { permissions } = useCurrentUser();
  if (!permissions.includes("tickets.work")) {
    return (
      <EmptyState icon={BookText} title="You have no articles yet">
        Choose “New article” to write one. The articles that others made you the owner of are here
        too.
      </EmptyState>
    );
  }
  return (
    <EmptyState
      icon={BookText}
      title="You have no articles yet"
      action={
        <Button asChild variant="outline">
          <Link href="/queue">Go to the mentor queue</Link>
        </Button>
      }
    >
      Open a ticket that you resolved and choose “Propose article”: the solution is filled in for
      you. Or choose “New article” to start with an empty page.
    </EmptyState>
  );
}

type NothingProps = { icon: LucideIcon; title: string; text: string };

const NOTHING: Record<Exclude<ArticleListName, "mine">, NothingProps> = {
  review: {
    icon: Inbox,
    title: "Nothing waits for a review",
    text: "Articles appear here by themselves when they are sent for review.",
  },
  reported: {
    icon: Flag,
    title: "No reported articles",
    text: "When a reader reports an article as outdated or incorrect, it appears here.",
  },
  archived: {
    icon: Archive,
    title: "No archived articles",
    text: "Articles that are no longer in use are kept here, and can be restored.",
  },
};

function Nothing({ icon, title, text }: NothingProps) {
  return (
    <EmptyState icon={icon} title={title}>
      {text}
    </EmptyState>
  );
}

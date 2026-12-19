"use client";

import { BookText, Search, SearchX, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { FilterChip } from "@/components/filter-chip";
import { EmptyState, ErrorState, LoadingRows, Pager } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatDate } from "@/lib/format";
import type { ArticleListItem, ArticleTopics } from "@/types/api";

import { changeListAddress, useListAddress } from "./list-address";
import {
  ARTICLES_PER_PAGE,
  type KnowledgeFilters,
  useArticleTopics,
  useKnowledgeBase,
} from "./queries";
import { forReaders } from "./readers";

const SORTS = { best: "Best match first", newest: "Newest first", title: "Title, A to Z" };

/** Another filter starts again on the first page. */
function filterBy(parts: Partial<Record<"search" | "category" | "tag" | "sort", string>>) {
  changeListAddress({ ...parts, page: "" });
}

function showAll() {
  filterBy({ search: "", category: "", tag: "", sort: "" });
}

/** The approved articles that the user may open: search them, or browse by category and tag. */
export function KnowledgeBase() {
  const part = useListAddress();
  const filters: KnowledgeFilters = {
    search: part("search"),
    category: part("category"),
    tag: part("tag"),
    sort: part("sort"),
    page: Math.max(1, Math.trunc(Number(part("page"))) || 1),
  };
  const topics = useArticleTopics();
  const isFiltered = Boolean(filters.search || filters.category || filters.tag);
  return (
    <div className="space-y-5">
      <div role="search" aria-label="Find articles" className="space-y-3">
        <div className="flex flex-wrap items-end gap-3">
          <SearchField value={filters.search} />
          <SortField search={filters.search} value={filters.sort} />
        </div>
        {topics.data && topics.data.total > 0 && <Topics topics={topics.data} filters={filters} />}
        {isFiltered && (
          <Button variant="ghost" size="sm" onClick={showAll}>
            <X aria-hidden /> Clear filters
          </Button>
        )}
      </div>
      <Results filters={filters} isFiltered={isFiltered} />
    </div>
  );
}

/** Waits a moment while somebody types, so that not every letter starts a search. */
function SearchField({ value }: { value: string }) {
  const [text, setText] = useState(value);
  const [sent, setSent] = useState(value);
  const [seen, setSeen] = useState(value);
  // Counts changes of the address from outside, which stop a search that was still being typed.
  const [outside, setOutside] = useState(0);
  // The address also changes without this field, for example with a link in the menu or with
  // "Clear filters".
  if (value !== seen) {
    setSeen(value);
    if (value !== sent) {
      setSent(value);
      setText(value);
      setOutside(outside + 1);
    }
  }
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  useEffect(() => clearTimeout(timer.current), [outside]);
  function type(next: string) {
    setText(next);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      setSent(next.trim());
      filterBy({ search: next.trim() });
    }, 300);
  }
  return (
    <div className="relative min-w-0 flex-1 basis-64">
      <Label htmlFor="article-search" className="sr-only">
        Search articles
      </Label>
      <Search
        aria-hidden
        className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
      />
      <Input
        id="article-search"
        type="search"
        placeholder="Search by words, title or tag"
        className="pl-9"
        maxLength={200}
        value={text}
        onChange={(event) => type(event.target.value)}
      />
    </div>
  );
}

function SortField({ search, value }: { search: string; value: string }) {
  const usual = search ? "best" : "newest";
  return (
    <div className="flex items-center gap-2">
      <Label htmlFor="article-sort" className="text-xs text-muted-foreground">
        Sort
      </Label>
      <NativeSelect
        id="article-sort"
        value={value in SORTS && (search || value !== "best") ? value : usual}
        onChange={({ target }) => filterBy({ sort: target.value === usual ? "" : target.value })}
      >
        {Object.entries(SORTS)
          .filter(([sort]) => search || sort !== "best")
          .map(([sort, label]) => (
            <NativeSelectOption key={sort} value={sort}>
              {label}
            </NativeSelectOption>
          ))}
      </NativeSelect>
    </div>
  );
}

// On a phone one line that scrolls sideways, so that the articles stay in sight.
const CHIPS =
  "-mx-4 flex items-center gap-2 overflow-x-auto px-4 py-1 sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0";

function Topics({ topics, filters }: { topics: ArticleTopics; filters: KnowledgeFilters }) {
  const { total, categories, tags } = topics;
  // A link can lead to a tag that is not one of the most used ones.
  const isListed = tags.some(({ name }) => name === filters.tag);
  return (
    <>
      <div role="group" aria-label="Categories" className={CHIPS}>
        <FilterChip
          text={`All categories (${total})`}
          pressed={!filters.category}
          onClick={() => filterBy({ category: "" })}
        />
        {categories.map(({ category: { id, name }, articles }) => (
          <FilterChip
            key={id}
            text={`${name} (${articles})`}
            pressed={filters.category === id}
            onClick={() => filterBy({ category: filters.category === id ? "" : id })}
          />
        ))}
      </div>
      {(tags.length > 0 || filters.tag) && (
        <div role="group" aria-label="Tags" className={CHIPS}>
          {filters.tag && !isListed && (
            <FilterChip text={`#${filters.tag}`} pressed onClick={() => filterBy({ tag: "" })} />
          )}
          {tags.map(({ name, articles }) => (
            <FilterChip
              key={name}
              text={`#${name} (${articles})`}
              pressed={filters.tag === name}
              onClick={() => filterBy({ tag: filters.tag === name ? "" : name })}
            />
          ))}
        </div>
      )}
    </>
  );
}

function Results({ filters, isFiltered }: { filters: KnowledgeFilters; isFiltered: boolean }) {
  const articles = useKnowledgeBase(filters);
  if (articles.isPending) return <LoadingRows />;
  if (!articles.data || (articles.error && articles.isPlaceholderData)) {
    return <ErrorState error={articles.error} onRetry={() => articles.refetch()} />;
  }
  const { items, total } = articles.data;
  if (total === 0 && !isFiltered) {
    return (
      <EmptyState icon={BookText} title="No articles yet">
        Solutions that colleagues write and a reviewer approves appear here.
      </EmptyState>
    );
  }
  return (
    <section aria-label="Articles found" aria-busy={articles.isPlaceholderData}>
      <p role="status" className="mb-2 text-sm text-muted-foreground">
        {total === 1 ? "1 article" : `${total} articles`}
        {filters.search && ` for “${filters.search}”`}
      </p>
      {total === 0 ? (
        <EmptyState
          icon={SearchX}
          title="No article fits"
          action={
            <Button variant="outline" onClick={showAll}>
              Show all articles
            </Button>
          }
        >
          Try other words or another category. You can also ask the AI assistant or a senior
          employee.
        </EmptyState>
      ) : (
        <ul className="divide-y rounded-xl border bg-card">
          {items.map((article) => (
            <ArticleRow key={article.id} article={article} />
          ))}
        </ul>
      )}
      <Pager
        offset={(filters.page - 1) * ARTICLES_PER_PAGE}
        limit={ARTICLES_PER_PAGE}
        total={total}
        onChange={(offset) => {
          const page = offset / ARTICLES_PER_PAGE + 1;
          changeListAddress({ page: page > 1 ? String(page) : "" });
        }}
      />
    </section>
  );
}

function ArticleRow({ article }: { article: ArticleListItem }) {
  const facts = [
    article.category?.name,
    article.tags.map((tag) => `#${tag}`).join(" "),
    forReaders<string | null>(article.access, {
      everyone: null,
      nobody: "for nobody yet",
      some: (readers) => `only for ${readers}`,
    }),
    article.published_at && `approved ${formatDate(article.published_at)}`,
  ];
  return (
    <li>
      <Link
        href={`/articles/${article.id}`}
        className="block rounded-xl px-4 py-3 outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <span className="block font-medium wrap-break-word">{article.title}</span>
        <span className="line-clamp-2 text-sm wrap-break-word">{article.summary}</span>
        <span className="text-xs text-muted-foreground">{facts.filter(Boolean).join(" · ")}</span>
      </Link>
    </li>
  );
}

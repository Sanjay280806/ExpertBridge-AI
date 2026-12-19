"use client";

import { useQuery } from "@tanstack/react-query";
import { SearchX } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Section } from "@/features/dashboard/section";
import { api } from "@/lib/api";
import type { SearchResults } from "@/types/api";

/** Where to see every result. Only the article list takes the words in its address. */
const MORE: Record<string, (q: string) => string> = {
  articles: (q) => `/articles?search=${encodeURIComponent(q)}`,
  conversations: () => "/assistant",
  tickets: () => "/tickets",
  modules: () => "/learning",
  mentors: () => "/mentors",
};

/** Search everything (slice 6.10): only what you may open, grouped. */
export function SearchView({ query }: { query: string }) {
  const router = useRouter();
  const [text, setText] = useState(query);
  const id = useId();
  const q = query.trim();
  const results = useQuery({
    queryKey: ["search", q],
    queryFn: () => api<SearchResults>(`/search?q=${encodeURIComponent(q)}`),
    enabled: q.length >= 2,
  });
  const found = results.data?.groups.filter((group) => group.total > 0) ?? [];
  return (
    <>
      <PageHeader
        title="Search"
        description="Articles, your conversations, tickets you can open, learning modules and mentors. You only find what you may open."
      />
      <form
        role="search"
        className="mb-6 flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          router.replace(`/search?q=${encodeURIComponent(text.trim())}`);
        }}
      >
        <label htmlFor={id} className="sr-only">
          Search everything
        </label>
        <Input
          id={id}
          type="search"
          maxLength={200}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <Button type="submit">Search</Button>
      </form>
      {q.length < 2 && (
        <p className="text-sm text-muted-foreground">Type at least two characters.</p>
      )}
      {results.isFetching && !results.data && <LoadingRows rows={4} />}
      {results.isError && <ErrorState error={results.error} onRetry={() => results.refetch()} />}
      {!!results.data?.suggestions.length && (
        <p className="mb-6 text-sm">
          <span className="text-muted-foreground">Suggestions: </span>
          {results.data.suggestions.map((suggestion, index) => (
            <span key={suggestion}>
              {index > 0 && ", "}
              <Link
                className="text-primary underline-offset-4 hover:underline"
                href={`/search?q=${encodeURIComponent(suggestion)}`}
              >
                {suggestion}
              </Link>
            </span>
          ))}
        </p>
      )}
      {results.data && found.length === 0 && (
        <EmptyState icon={SearchX} title="Nothing found">
          Try other words, or ask the AI assistant.
        </EmptyState>
      )}
      <div className="space-y-8">
        {found.map((group) => (
          <Section
            key={group.kind}
            title={group.label}
            count={group.total}
            link={
              group.total > group.items.length
                ? { href: MORE[group.kind]!(q), label: "See all" }
                : undefined
            }
          >
            <ul className="divide-y rounded-xl border bg-card">
              {group.items.map((hit) => (
                <li key={hit.id}>
                  <Link
                    href={hit.href}
                    className="block px-4 py-3 outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
                  >
                    <span className="block font-medium">{hit.title}</span>
                    {hit.detail && (
                      <span className="block truncate text-sm text-muted-foreground">
                        {hit.detail}
                      </span>
                    )}
                  </Link>
                </li>
              ))}
            </ul>
          </Section>
        ))}
      </div>
    </>
  );
}

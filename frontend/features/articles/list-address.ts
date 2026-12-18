import { useSearchParams } from "next/navigation";

type Part = "view" | "search" | "category" | "tag" | "sort" | "page";

/**
 * What the page of articles shows is part of its address. So the browser's back button returns to
 * the same results, and other pages can link to a category, a tag or the articles to review.
 */
export function useListAddress(): (part: Part) => string {
  const parts = useSearchParams();
  return (part) => parts.get(part) ?? "";
}

/** Changes these parts and keeps the others. An empty part is left out of the address. */
export function changeListAddress(parts: Partial<Record<Part, string>>) {
  const query = new URLSearchParams(window.location.search);
  for (const [part, value] of Object.entries(parts)) {
    if (value) query.set(part, value);
    else query.delete(part);
  }
  window.history.replaceState(null, "", query.size > 0 ? `?${query}` : window.location.pathname);
}

/** The knowledge base with only the articles that have this tag or category. */
export function listLink(parts: { tag: string } | { category: string }): string {
  return `/articles?${new URLSearchParams(parts)}`;
}

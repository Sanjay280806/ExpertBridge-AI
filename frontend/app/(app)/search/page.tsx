import type { Metadata } from "next";

import { SearchView } from "@/features/search/search-view";

export const metadata: Metadata = { title: "Search" };

export default async function SearchPage(props: PageProps<"/search">) {
  const { q } = await props.searchParams;
  const query = typeof q === "string" ? q : "";
  return <SearchView key={query} query={query} />;
}

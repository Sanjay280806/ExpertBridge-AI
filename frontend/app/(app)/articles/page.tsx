import type { Metadata } from "next";
import { Suspense } from "react";

import { ArticleListView } from "@/features/articles/article-list";

export const metadata: Metadata = { title: "Knowledge base" };

export default function ArticlesPage() {
  return (
    // The filters are read from the address, which only the browser knows.
    <Suspense>
      <ArticleListView />
    </Suspense>
  );
}

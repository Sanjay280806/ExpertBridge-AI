import type { Metadata } from "next";

import { ArticleView } from "@/features/articles/article-view";

export const metadata: Metadata = { title: "Article" };

/** Open to everyone who is signed in: the API decides who may read an article. */
export default async function ArticlePage({ params }: PageProps<"/articles/[id]">) {
  const { id } = await params;
  return <ArticleView id={id} />;
}

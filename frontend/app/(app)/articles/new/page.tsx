import type { Metadata } from "next";

import { NewArticleView } from "@/features/articles/editor-pages";
import { RequirePermission } from "@/features/auth/session";

export const metadata: Metadata = { title: "New article" };

export default async function NewArticlePage({ searchParams }: PageProps<"/articles/new">) {
  const { ticket } = await searchParams;
  const ticketId = typeof ticket === "string" && ticket ? ticket : undefined;
  return (
    <RequirePermission permission="articles.propose">
      <NewArticleView key={ticketId} ticketId={ticketId} />
    </RequirePermission>
  );
}

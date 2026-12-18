import type { Metadata } from "next";

import { EditArticleView } from "@/features/articles/editor-pages";

export const metadata: Metadata = { title: "Edit article" };

export default async function EditArticlePage({ params }: PageProps<"/articles/[id]/edit">) {
  const { id } = await params;
  return <EditArticleView key={id} id={id} />;
}

import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { SourceDetailView } from "@/features/knowledge/source-detail-view";

export const metadata: Metadata = { title: "Document" };

export default async function SourcePage({ params }: PageProps<"/admin/knowledge/[id]">) {
  const { id } = await params;
  return (
    <RequirePermission permission="knowledge.manage">
      <SourceDetailView sourceId={id} />
    </RequirePermission>
  );
}

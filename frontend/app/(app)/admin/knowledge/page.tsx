import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { KnowledgeView } from "@/features/knowledge/knowledge-view";

export const metadata: Metadata = { title: "Company documents" };

export default function KnowledgePage() {
  return (
    <RequirePermission permission="knowledge.manage">
      <KnowledgeView />
    </RequirePermission>
  );
}

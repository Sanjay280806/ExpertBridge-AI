import type { Metadata } from "next";

import { AssistantView } from "@/features/assistant/assistant-view";
import { RequirePermission } from "@/features/auth/session";

export const metadata: Metadata = { title: "AI assistant" };

export default function AssistantPage() {
  return (
    <RequirePermission permission="assistant.use">
      <AssistantView />
    </RequirePermission>
  );
}

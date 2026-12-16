import type { Metadata } from "next";

import { AssistantView } from "@/features/assistant/assistant-view";
import { RequirePermission } from "@/features/auth/session";

export const metadata: Metadata = { title: "AI assistant" };

export default async function ConversationPage({ params }: PageProps<"/assistant/[id]">) {
  const { id } = await params;
  return (
    <RequirePermission permission="assistant.use">
      <AssistantView conversationId={id} />
    </RequirePermission>
  );
}

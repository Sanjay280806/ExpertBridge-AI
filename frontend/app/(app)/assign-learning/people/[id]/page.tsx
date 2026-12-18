import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { SharedProgressView } from "@/features/learning-progress/mentee-views";

export const metadata: Metadata = { title: "Shared progress" };

export default async function SharedProgressPage({
  params,
}: PageProps<"/assign-learning/people/[id]">) {
  const { id } = await params;
  return (
    <RequirePermission permission="learning.assign">
      <SharedProgressView userId={id} />
    </RequirePermission>
  );
}

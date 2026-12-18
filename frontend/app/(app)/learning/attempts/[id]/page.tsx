import type { Metadata } from "next";

import { AttemptView } from "@/features/learning/attempt-view";

export const metadata: Metadata = { title: "Quiz attempt" };

export default async function AttemptPage({ params }: PageProps<"/learning/attempts/[id]">) {
  const { id } = await params;
  return <AttemptView id={id} />;
}

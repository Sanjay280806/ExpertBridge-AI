import type { Metadata } from "next";

import { ProgressView } from "@/features/learning/progress-view";

export const metadata: Metadata = { title: "My progress" };

export default function ProgressPage() {
  return <ProgressView />;
}

import type { Metadata } from "next";

import { PersonalView } from "@/features/analytics/personal-view";

export const metadata: Metadata = { title: "My figures" };

export default function PersonalAnalyticsPage() {
  return <PersonalView />;
}

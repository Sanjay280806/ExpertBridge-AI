import type { Metadata } from "next";

import { OrganisationView } from "@/features/analytics/organisation-view";

export const metadata: Metadata = { title: "Organisation figures" };

/** Administrators, and team leads for their own team. The API refuses everyone else. */
export default function OrganisationAnalyticsPage() {
  return <OrganisationView />;
}

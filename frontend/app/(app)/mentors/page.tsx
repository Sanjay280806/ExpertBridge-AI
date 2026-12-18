import type { Metadata } from "next";

import { MentorDirectoryView } from "@/features/mentors/directory-view";

export const metadata: Metadata = { title: "Find a mentor" };

export default function MentorsPage() {
  return <MentorDirectoryView />;
}

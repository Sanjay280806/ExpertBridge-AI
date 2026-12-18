import type { Metadata } from "next";

import { MentorProfileView } from "@/features/mentors/directory-view";

export const metadata: Metadata = { title: "Mentor" };

export default async function MentorPage({ params }: PageProps<"/mentors/[id]">) {
  const { id } = await params;
  return <MentorProfileView id={id} />;
}

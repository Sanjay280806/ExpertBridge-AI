import type { Metadata } from "next";

import { ModuleView } from "@/features/learning/module-view";

export const metadata: Metadata = { title: "Learning module" };

export default async function ModulePage({ params }: PageProps<"/learning/modules/[id]">) {
  const { id } = await params;
  return <ModuleView id={id} />;
}

import type { Metadata } from "next";

import { RequirePermission } from "@/features/auth/session";
import { ModuleEditor } from "@/features/learning-admin/module-editor";

export const metadata: Metadata = { title: "Edit module" };

export default async function ModuleEditorPage({ params }: PageProps<"/admin/learning/[id]">) {
  const { id } = await params;
  return (
    <RequirePermission permission="learning.manage">
      <ModuleEditor id={id} />
    </RequirePermission>
  );
}

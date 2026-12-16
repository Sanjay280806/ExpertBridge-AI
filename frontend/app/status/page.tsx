import type { Metadata } from "next";
import Link from "next/link";

import { Logo } from "@/components/logo";
import { PageHeader } from "@/components/states";
import { StatusView } from "@/features/admin/status-view";

export const metadata: Metadata = { title: "System status" };

export default function StatusPage() {
  return (
    <main className="mx-auto max-w-2xl p-6 sm:py-12">
      <Link href="/" aria-label="Go to your home page" className="mb-8 inline-block">
        <Logo />
      </Link>
      <PageHeader
        title="System status"
        description="Shows whether each part of ExpertBridge AI can be reached. Updates every 5 seconds."
      />
      <StatusView />
    </main>
  );
}

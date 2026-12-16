import { ArrowLeft } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { Logo } from "@/components/logo";
import { PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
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
      <Button asChild variant="outline" className="mt-8">
        <Link href="/">
          <ArrowLeft aria-hidden /> Back to the home page
        </Link>
      </Button>
    </main>
  );
}

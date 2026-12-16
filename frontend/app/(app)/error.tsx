"use client";

import { ErrorState } from "@/components/states";

/** Shown when a page stops working, so that the menu stays usable. */
export default function PageError({ error, retry }: { error: Error; retry: () => void }) {
  return (
    <div className="mx-auto max-w-lg pt-12">
      <h1 className="mb-4 text-xl font-semibold">This page stopped working</h1>
      <ErrorState error={error} onRetry={retry} />
    </div>
  );
}

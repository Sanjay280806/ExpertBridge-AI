import Link from "next/link";
import type { ReactNode } from "react";

import { Logo } from "@/components/logo";

/** A plain page for signing in or creating an account, outside the signed-in layout. */
export function AuthPage({ children }: { children: ReactNode }) {
  return (
    <main className="flex min-h-dvh flex-col p-6 sm:p-10">
      <Logo />
      <div className="m-auto w-full max-w-sm py-12">{children}</div>
      <Link
        href="/status"
        className="w-fit text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
      >
        System status
      </Link>
    </main>
  );
}

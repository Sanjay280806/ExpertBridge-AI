"use client";

import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useEffect } from "react";

import { useCurrentUser } from "@/features/auth/session";

export const WELCOME = "/welcome";

/**
 * Until the welcome steps are done, every page leads to them, once (spec §7.2). Afterwards the
 * welcome page leads home. The backend does not depend on this: it is only the order of pages.
 */
export function OnboardingGate({ children }: { children: ReactNode }) {
  const { onboarding_completed: done } = useCurrentUser();
  const pathname = usePathname();
  const router = useRouter();
  const elsewhere = done ? pathname === WELCOME : pathname !== WELCOME;
  useEffect(() => {
    if (elsewhere) router.replace(done ? "/" : WELCOME);
  }, [elsewhere, done, router]);
  return elsewhere ? null : children;
}

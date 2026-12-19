"use client";

import { useQuery } from "@tanstack/react-query";
import { Lock } from "lucide-react";
import Link from "next/link";
import { createContext, type ReactNode, useContext, useEffect } from "react";

import { EmptyState, ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api, isSignedOut } from "@/lib/api";
import { LanguageProvider } from "@/lib/i18n";
import { watchUser } from "@/lib/session-events";
import type { Me, Permission } from "@/types/api";

const CurrentUser = createContext<Me | null>(null);

/** Loads the signed-in user before any page inside it is shown. */
export function SessionProvider({ children }: { children: ReactNode }) {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/users/me"), staleTime: 60_000 });
  const userId = me.data?.id;
  useEffect(() => (userId ? watchUser(userId) : undefined), [userId]);

  if (me.data) {
    return (
      <CurrentUser value={me.data}>
        <LanguageProvider language={me.data.language ?? "en"}>{children}</LanguageProvider>
      </CurrentUser>
    );
  }
  if (me.error && !isSignedOut(me.error)) {
    return (
      <main className="mx-auto max-w-lg p-6 pt-24">
        <ErrorState error={me.error} onRetry={() => me.refetch()} />
      </main>
    );
  }
  // Also shown for the moment before the login page opens.
  return (
    <main role="status" className="mx-auto max-w-5xl space-y-4 p-6 pt-24">
      <span className="sr-only">Loading</span>
      <Skeleton className="h-8 w-56" />
      <Skeleton className="h-40 w-full" />
    </main>
  );
}

export function useCurrentUser(): Me {
  const user = useContext(CurrentUser);
  if (!user) throw new Error("useCurrentUser needs a SessionProvider around it");
  return user;
}

/** With a list, one of the permissions is enough. */
export function isAllowed(user: Me, permission: Permission | Permission[]): boolean {
  return [permission].flat().some((item) => user.permissions.includes(item));
}

/** Explains why a page is closed. The backend makes the real decision for every request. */
export function RequirePermission({
  permission,
  children,
}: {
  permission: Permission | Permission[];
  children: ReactNode;
}) {
  const user = useCurrentUser();
  if (isAllowed(user, permission)) return children;
  return (
    <div className="mx-auto max-w-lg pt-12">
      <h1 className="sr-only">Access denied</h1>
      <EmptyState
        icon={Lock}
        title="You do not have access to this page"
        action={
          <Button asChild variant="outline">
            <Link href="/">Go to your home page</Link>
          </Button>
        }
      >
        Your role does not include it. If you need it for your work, ask an administrator.
      </EmptyState>
    </div>
  );
}

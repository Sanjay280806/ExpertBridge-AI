"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { toast } from "sonner";

import { ApiError, errorMessage, isSignedOut } from "@/lib/api";

declare module "@tanstack/react-query" {
  interface Register {
    // Set by forms that show the problem next to the form instead of in a toast.
    mutationMeta: { showsOwnError?: boolean };
  }
}

/** A full page load also clears everything that was kept in memory for the previous user. */
function goToLogin() {
  const { pathname, search } = window.location;
  if (pathname === "/login") return;
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign(`/login?next=${encodeURIComponent(pathname + search)}`);
}

function createQueryClient(): QueryClient {
  return new QueryClient({
    queryCache: new QueryCache({
      onError: (error) => {
        if (isSignedOut(error)) goToLogin();
      },
    }),
    mutationCache: new MutationCache({
      onError: (error, _variables, _result, mutation) => {
        if (mutation.meta?.showsOwnError) return;
        if (isSignedOut(error)) goToLogin();
        else toast.error(errorMessage(error));
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: 5_000,
        // Retry when the server had a problem, not when it gave a clear answer.
        retry: (count, error) =>
          count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  });
}

let browserClient: QueryClient | undefined;

function getQueryClient(): QueryClient {
  // On the server each request needs its own client, so that users never share data.
  if (typeof window === "undefined") return createQueryClient();
  return (browserClient ??= createQueryClient());
}

export function Providers({ children }: { children: ReactNode }) {
  return <QueryClientProvider client={getQueryClient()}>{children}</QueryClientProvider>;
}

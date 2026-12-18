"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { toast } from "sonner";

import { ApiError, errorMessage, isSignedOut } from "@/lib/api";
import { pausePollingWhenIdle } from "@/lib/polling";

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

const SESSION_ENDED = "session-ended";

/** Leaves the page only when nothing is open yet. Otherwise typed text would be lost. */
function handleSignedOut(client: QueryClient) {
  if (!client.getQueryData(["me"])) {
    goToLogin();
    return;
  }
  toast.error("Your session has ended", {
    id: SESSION_ENDED,
    duration: Infinity,
    description: "Sign in again in a new tab. Then come back here and continue.",
    action: { label: "Sign in", onClick: () => window.open("/login", "_blank", "noopener") },
  });
}

export function createQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      onError: (error) => {
        if (isSignedOut(error)) handleSignedOut(client);
      },
      onSuccess: () => toast.dismiss(SESSION_ENDED),
    }),
    mutationCache: new MutationCache({
      onError: (error, _variables, _result, mutation) => {
        if (isSignedOut(error)) handleSignedOut(client);
        else if (!mutation.meta?.showsOwnError) toast.error(errorMessage(error));
      },
    }),
    defaultOptions: {
      // Without a connection, fail at once with a message instead of waiting without one.
      mutations: { networkMode: "always" },
      queries: {
        networkMode: "always",
        staleTime: 5_000,
        // Retry when the server had a problem, not when it gave a clear answer.
        retry: (count, error) =>
          count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  });
  return client;
}

let browserClient: QueryClient | undefined;

function getQueryClient(): QueryClient {
  // On the server each request needs its own client, so that users never share data.
  if (typeof window === "undefined") return createQueryClient();
  if (!browserClient) {
    browserClient = createQueryClient();
    pausePollingWhenIdle();
  }
  return browserClient;
}

export function Providers({ children }: { children: ReactNode }) {
  return <QueryClientProvider client={getQueryClient()}>{children}</QueryClientProvider>;
}

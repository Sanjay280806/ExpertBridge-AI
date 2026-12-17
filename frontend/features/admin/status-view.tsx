"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { CircleCheck, CircleMinus, CircleX, FlaskConical, type LucideIcon } from "lucide-react";

import { ErrorState, LoadingRows } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import type { AITest, Health, Me } from "@/types/api";

const PARTS: Record<string, { name: string; purpose: string }> = {
  database: { name: "Database", purpose: "Stores accounts, conversations and tickets" },
  redis: { name: "Job queue", purpose: "Passes work to the document worker" },
  worker: { name: "Document worker", purpose: "Prepares uploaded documents for search" },
  vector_store: { name: "Document search", purpose: "Finds passages that match a question" },
  ai_model: { name: "AI model", purpose: "Writes answers from the passages found" },
};

const STATES: Record<string, { label: string; icon: LucideIcon; className: string }> = {
  up: { label: "Connected", icon: CircleCheck, className: "bg-success-soft text-success" },
  down: { label: "Down", icon: CircleX, className: "bg-destructive/10 text-destructive" },
  degraded: {
    label: "Partly working",
    icon: CircleMinus,
    className: "bg-warning-soft text-warning",
  },
  simulated: {
    label: "Simulated",
    icon: FlaskConical,
    className: "bg-warning-soft text-warning",
  },
  not_configured: {
    label: "Not set up",
    icon: CircleMinus,
    className: "bg-warning-soft text-warning",
  },
};

/** Read without the usual client, because "down" arrives as an error status with useful details. */
async function fetchHealth(): Promise<Health> {
  const response = await fetch("/api/v1/health/ready").catch(() => null);
  const health = await response?.json().catch(() => null);
  if (!health?.status) {
    throw new ApiError(
      0,
      "UNREACHABLE",
      "The API is not running, so no other part can be checked.",
    );
  }
  return health;
}

/** Works without signing in, because signing in needs the parts that this page checks. */
export function StatusView() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 5_000,
    retry: false,
  });

  if (health.isPending) return <LoadingRows rows={6} />;
  return (
    <div className="space-y-8">
      {health.isError ? (
        <ErrorState error={health.error} onRetry={() => health.refetch()} />
      ) : (
        <ul className="divide-y rounded-xl border bg-card">
          <Part name="API" purpose="Answers every request from this website" state="up" />
          {!health.data.components && (
            <Part
              name="Everything else"
              purpose="Database, document search and AI. Details are hidden in production."
              state={health.data.status === "ok" ? "up" : health.data.status}
            />
          )}
          {Object.entries(health.data.components ?? {}).map(([key, state]) => (
            <Part
              key={key}
              name={PARTS[key]?.name ?? key}
              purpose={PARTS[key]?.purpose}
              state={state}
            />
          ))}
        </ul>
      )}
      {health.data?.components && <AITestPart />}
    </div>
  );
}

/** A status with an icon and a word, so it never depends on colour alone. */
export function StatusBadge({ state }: { state: string }) {
  const { label, icon: Icon, className } = STATES[state] ?? STATES.down;
  return (
    <Badge className={className}>
      <Icon aria-hidden /> {label}
    </Badge>
  );
}

function Part({ name, purpose, state }: { name: string; purpose?: string; state: string }) {
  return (
    <li className="flex items-center justify-between gap-4 px-4 py-3">
      <div>
        <p className="font-medium">{name}</p>
        <p className="text-sm text-muted-foreground">{purpose}</p>
      </div>
      <StatusBadge state={state} />
    </li>
  );
}

function AITestPart() {
  // Asked quietly: a visitor who is not signed in simply does not see the test.
  const me = useQuery({
    queryKey: ["status-page-user"],
    queryFn: () => api<Me>("/users/me").catch(() => null),
    retry: false,
  });
  const test = useMutation({
    mutationFn: () => api<AITest>("/dev/ai-test", { method: "POST" }),
    meta: { showsOwnError: true },
  });

  if (!me.data?.permissions.includes("system.view")) {
    return (
      <p className="text-sm text-muted-foreground">
        Administrators can also send a test message to the AI model after signing in.
      </p>
    );
  }
  return (
    <section aria-labelledby="ai-test" className="rounded-xl border bg-card p-4">
      <h2 id="ai-test" className="font-semibold">
        Test the AI model
      </h2>
      <p className="mt-1 text-sm text-muted-foreground">
        Sends “Say hello” through the API to the model and shows the reply.
      </p>
      <Button className="mt-3" disabled={test.isPending} onClick={() => test.mutate()}>
        {test.isPending ? "Waiting for the model…" : "Send test message"}
      </Button>
      <div aria-live="polite" className="mt-4 empty:hidden">
        {test.error && <ErrorState error={test.error} />}
        {test.data && (
          <figure className="rounded-lg bg-ai-soft p-3">
            <blockquote className="wrap-break-word">{test.data.reply}</blockquote>
            <figcaption className="mt-2 font-mono text-xs text-muted-foreground">
              {test.data.provider} · {test.data.model} · {test.data.duration_ms} ms
            </figcaption>
          </figure>
        )}
      </div>
    </section>
  );
}

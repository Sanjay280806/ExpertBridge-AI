"use client";

import { useQuery } from "@tanstack/react-query";
import { CircleCheck, CircleX } from "lucide-react";

import { ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Section } from "@/features/dashboard/section";
import { api } from "@/lib/api";
import type { Configuration } from "@/types/api";

function Facts({ items, label }: { items: Record<string, unknown>; label: string }) {
  return (
    <dl
      aria-label={label}
      className="grid gap-x-6 gap-y-2 rounded-xl border bg-card p-4 sm:grid-cols-2"
    >
      {Object.entries(items).map(([key, value]) => (
        <div key={key} className="flex justify-between gap-3 text-sm">
          <dt className="text-muted-foreground">{key.replaceAll("_", " ")}</dt>
          <dd className="text-right font-medium break-all">
            {value === null || value === "" ? "—" : String(value)}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** Read-only configuration (slice 6.6). Secrets show only whether they are set. */
export function ConfigView() {
  const config = useQuery({
    queryKey: ["config"],
    queryFn: () => api<Configuration>("/admin/config"),
  });
  return (
    <>
      <PageHeader
        title="Configuration"
        description="What the application runs with. Read-only: change it in the server's environment file, or on the admin pages for the organisation's settings. Secrets are never shown."
      />
      {config.isPending && <LoadingRows rows={4} />}
      {config.isError && <ErrorState error={config.error} onRetry={() => config.refetch()} />}
      {config.data && (
        <div className="space-y-10">
          <Section
            title="AI"
            description={`Environment: ${config.data.environment}. Files: ${config.data.file_storage ?? "local"}. Email: ${config.data.email ? "on" : "off"}`}
          >
            <Facts items={config.data.ai} label="AI" />
          </Section>
          <Section title="Secrets">
            <ul className="grid gap-2 rounded-xl border bg-card p-4 sm:grid-cols-2">
              {config.data.secrets.map((secret) => (
                <li key={secret.name} className="flex items-center gap-2 text-sm">
                  {secret.set ? (
                    <CircleCheck aria-hidden className="size-4 text-primary" />
                  ) : (
                    <CircleX aria-hidden className="size-4 text-muted-foreground" />
                  )}
                  <span className="font-mono">{secret.name}</span>
                  <span className="text-muted-foreground">{secret.set ? "set" : "not set"}</span>
                </li>
              ))}
            </ul>
          </Section>
          <Section title="Limits">
            <Facts items={config.data.limits} label="Limits" />
          </Section>
          <Section title="Organisation settings">
            <Facts items={config.data.settings} label="Organisation settings" />
          </Section>
        </div>
      )}
    </>
  );
}

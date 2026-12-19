"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ScrollText } from "lucide-react";
import { useId, useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader, Pager } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { AuditEntry, AuditFilters, Page } from "@/types/api";

const LIMIT = 25;

type Filters = {
  action: string;
  entity_type: string;
  entity_id: string;
  since: string;
  until: string;
};
const NONE: Filters = { action: "", entity_type: "", entity_id: "", since: "", until: "" };

/** Groups such as "document." from full action names, for the filter. */
function groups(actions: string[]): string[] {
  return [...new Set(actions.map((action) => `${action.split(".")[0]}.`))];
}

function facts(entry: AuditEntry): string {
  return Object.entries(entry.facts)
    .map(([key, value]) => `${key}: ${Array.isArray(value) ? value.join(", ") : String(value)}`)
    .join(" · ");
}

/** The audit log (slice 6.6): who did what and when. Never message text. */
export function AuditView() {
  const [filters, setFilters] = useState<Filters>(NONE);
  const [offset, setOffset] = useState(0);
  const options = useQuery({
    queryKey: ["audit", "filters"],
    queryFn: () => api<AuditFilters>("/admin/audit/filters"),
  });
  const params = new URLSearchParams({ limit: String(LIMIT), offset: String(offset) });
  if (filters.action) params.set("action", filters.action);
  if (filters.entity_type) params.set("entity_type", filters.entity_type);
  if (filters.entity_id.trim()) params.set("entity_id", filters.entity_id.trim());
  if (filters.since) params.set("since", new Date(filters.since).toISOString());
  if (filters.until) params.set("until", new Date(filters.until).toISOString());
  const entries = useQuery({
    queryKey: ["audit", "entries", filters, offset],
    queryFn: () => api<Page<AuditEntry>>(`/admin/audit?${params}`),
    placeholderData: keepPreviousData,
  });
  const set = (change: Partial<Filters>) => {
    setFilters({ ...filters, ...change });
    setOffset(0);
  };
  const ids = { action: useId(), type: useId(), entity: useId(), since: useId(), until: useId() };
  const actions = options.data?.actions ?? [];

  return (
    <>
      <PageHeader
        title="Audit log"
        description="Who did what and when: sign-ins, role changes, documents, articles, tickets and settings. Entries hold IDs and small facts, never the text of messages."
      />
      <form
        aria-label="Filter the audit log"
        className="mb-4 grid gap-3 rounded-xl border bg-card p-4 sm:grid-cols-2 lg:grid-cols-5"
        onSubmit={(event) => event.preventDefault()}
      >
        <Field>
          <FieldLabel htmlFor={ids.action}>Action</FieldLabel>
          <NativeSelect
            id={ids.action}
            value={filters.action}
            onChange={(event) => set({ action: event.target.value })}
          >
            <NativeSelectOption value="">Every action</NativeSelectOption>
            {groups(actions).map((group) => (
              <NativeSelectOption key={group} value={group}>
                Every {group.slice(0, -1)} action
              </NativeSelectOption>
            ))}
            {actions.map((action) => (
              <NativeSelectOption key={action} value={action}>
                {action}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.type}>About</FieldLabel>
          <NativeSelect
            id={ids.type}
            value={filters.entity_type}
            onChange={(event) => set({ entity_type: event.target.value })}
          >
            <NativeSelectOption value="">Anything</NativeSelectOption>
            {(options.data?.entity_types ?? []).map((type) => (
              <NativeSelectOption key={type} value={type}>
                {type.replaceAll("_", " ")}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.entity}>ID</FieldLabel>
          <Input
            id={ids.entity}
            placeholder="A document's ID, for example"
            value={filters.entity_id}
            onChange={(event) => set({ entity_id: event.target.value })}
          />
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.since}>From</FieldLabel>
          <Input
            id={ids.since}
            type="date"
            value={filters.since}
            onChange={(event) => set({ since: event.target.value })}
          />
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.until}>Before</FieldLabel>
          <Input
            id={ids.until}
            type="date"
            value={filters.until}
            onChange={(event) => set({ until: event.target.value })}
          />
        </Field>
        <div className="sm:col-span-2 lg:col-span-5">
          <Button type="button" variant="ghost" size="sm" onClick={() => set(NONE)}>
            Clear filters
          </Button>
        </div>
      </form>
      {entries.isPending && <LoadingRows rows={5} />}
      {entries.isError && <ErrorState error={entries.error} onRetry={() => entries.refetch()} />}
      {entries.data?.total === 0 && (
        <EmptyState icon={ScrollText} title="Nothing found">
          No entry matches these filters.
        </EmptyState>
      )}
      {!!entries.data?.items.length && (
        <>
          <div className="overflow-x-auto rounded-xl border bg-card">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>When</TableHead>
                  <TableHead>Who</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead>About</TableHead>
                  <TableHead>Details</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {entries.data.items.map((entry) => (
                  <TableRow key={entry.id}>
                    <TableCell className="whitespace-nowrap">
                      {formatDateTime(entry.created_at)}
                    </TableCell>
                    <TableCell>{entry.actor?.name ?? "System"}</TableCell>
                    <TableCell className="font-mono text-xs">{entry.action}</TableCell>
                    <TableCell className="text-sm">
                      {entry.entity_name ?? entry.entity_type.replaceAll("_", " ")}
                      {entry.entity_id && (
                        <span className="block font-mono text-xs text-muted-foreground">
                          {entry.entity_id}
                        </span>
                      )}
                    </TableCell>
                    <TableCell className="max-w-xs text-xs whitespace-normal text-muted-foreground">
                      {facts(entry) || "—"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <Pager offset={offset} limit={LIMIT} total={entries.data.total} onChange={setOffset} />
        </>
      )}
    </>
  );
}

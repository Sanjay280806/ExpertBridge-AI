"use client";

import { Search, X } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { cn } from "@/lib/utils";
import type { TicketCounts as Counts, TicketPriority, TicketStatus } from "@/types/api";

import {
  type TicketFilters,
  type TicketSort,
  type TicketView,
  useTicketCounts,
  useTicketFormOptions,
} from "./queries";
import { PRIORITY_LABEL, STATUS } from "./ticket-list";

const PRIORITIES: TicketPriority[] = ["urgent", "high", "normal", "low"];
const AGES = [1, 3, 7, 30];
const SORTS: Record<TicketSort, string> = {
  priority: "Most important first",
  oldest: "Oldest first",
  newest: "Newest first",
  updated: "Recently updated",
};

export function hasFilters(filters: TicketFilters): boolean {
  return Object.entries(filters).some(
    ([name, value]) => name !== "sort" && value !== undefined && value !== "",
  );
}

type FilterProps = {
  id: string;
  value: TicketFilters;
  onChange: (filters: TicketFilters) => void;
  /** The statuses that can occur in this list. Without any, there is no status filter. */
  statuses?: TicketStatus[];
  defaultSort: TicketSort;
};

/** Search, filters and sorting for a list. Typing in the search waits a moment before asking. */
export function TicketFilterBar({ id, value, onChange, statuses = [], defaultSort }: FilterProps) {
  const options = useTicketFormOptions(true);
  const [text, setText] = useState(value.search ?? "");
  useEffect(() => {
    if (text === (value.search ?? "")) return;
    const timer = setTimeout(() => onChange({ ...value, search: text || undefined }), 300);
    return () => clearTimeout(timer);
  }, [text, value, onChange]);

  const set = (change: Partial<TicketFilters>) => onChange({ ...value, ...change });
  return (
    <div role="search" aria-label="Filter tickets" className="space-y-3">
      <div className="relative">
        <Label htmlFor={`${id}-search`} className="sr-only">
          Search tickets
        </Label>
        <Search
          aria-hidden
          className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
        />
        <Input
          id={`${id}-search`}
          type="search"
          placeholder="Search by number, title or description"
          className="pl-9"
          maxLength={200}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {statuses.length > 0 && (
          <Choice id={`${id}-status`} label="Status">
            <NativeSelect
              id={`${id}-status`}
              value={value.status ?? ""}
              onChange={(event) =>
                set({ status: (event.target.value || undefined) as TicketStatus | undefined })
              }
            >
              <NativeSelectOption value="">All statuses</NativeSelectOption>
              {statuses.map((status) => (
                <NativeSelectOption key={status} value={status}>
                  {STATUS[status].label}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Choice>
        )}
        <Choice id={`${id}-priority`} label="Priority">
          <NativeSelect
            id={`${id}-priority`}
            value={value.priority ?? ""}
            onChange={(event) =>
              set({ priority: (event.target.value || undefined) as TicketPriority | undefined })
            }
          >
            <NativeSelectOption value="">All priorities</NativeSelectOption>
            {PRIORITIES.map((priority) => (
              <NativeSelectOption key={priority} value={priority}>
                {PRIORITY_LABEL[priority]}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Choice>
        <Choice id={`${id}-category`} label="Category">
          <NativeSelect
            id={`${id}-category`}
            value={value.category_id ?? ""}
            onChange={(event) => set({ category_id: event.target.value || undefined })}
          >
            <NativeSelectOption value="">All categories</NativeSelectOption>
            {options.data?.categories.map((category) => (
              <NativeSelectOption key={category.id} value={category.id}>
                {category.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Choice>
        <Choice id={`${id}-age`} label="Age">
          <NativeSelect
            id={`${id}-age`}
            value={value.min_age_days ?? ""}
            onChange={(event) =>
              set({ min_age_days: event.target.value ? Number(event.target.value) : undefined })
            }
          >
            <NativeSelectOption value="">Any age</NativeSelectOption>
            {AGES.map((days) => (
              <NativeSelectOption key={days} value={days}>
                {days === 1 ? "Older than 1 day" : `Older than ${days} days`}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Choice>
        <Choice id={`${id}-sort`} label="Sort">
          <NativeSelect
            id={`${id}-sort`}
            value={value.sort ?? defaultSort}
            onChange={(event) => set({ sort: event.target.value as TicketSort })}
          >
            {Object.entries(SORTS).map(([sort, label]) => (
              <NativeSelectOption key={sort} value={sort}>
                {label}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Choice>
      </div>
      {hasFilters(value) && (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            setText("");
            onChange({ sort: value.sort });
          }}
        >
          <X aria-hidden /> Clear filters
        </Button>
      )}
    </div>
  );
}

function Choice({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <Label htmlFor={id} className="text-xs text-muted-foreground">
        {label}
      </Label>
      {children}
    </div>
  );
}

type CountProps = {
  view: TicketView;
  label: string;
  value: TicketFilters;
  onChange: (filters: TicketFilters) => void;
  /** Status counts are shown, and can be chosen, only where the list has a status filter. */
  showStatus?: boolean;
};

/** Counts by priority and status. Choosing one filters the list; choosing it again clears it. */
export function TicketCounts({ view, label, value, onChange, showStatus = true }: CountProps) {
  const counts = useTicketCounts(view);
  if (!counts.data || counts.data.total === 0) return null;
  const { by_priority, by_status } = counts.data;
  return (
    <div role="group" aria-label={label} className="flex flex-wrap items-center gap-2 text-sm">
      <span className="text-muted-foreground">{counts.data.total} in total:</span>
      {PRIORITIES.filter((priority) => by_priority[priority]).map((priority) => (
        <CountButton
          key={priority}
          text={`${PRIORITY_LABEL[priority]}: ${by_priority[priority]}`}
          pressed={value.priority === priority}
          onClick={() =>
            onChange({ ...value, priority: value.priority === priority ? undefined : priority })
          }
        />
      ))}
      {showStatus &&
        (Object.keys(STATUS) as TicketStatus[])
          .filter((status) => by_status[status])
          .map((status) => (
            <CountButton
              key={status}
              text={`${STATUS[status].label}: ${by_status[status]}`}
              pressed={value.status === status}
              onClick={() =>
                onChange({ ...value, status: value.status === status ? undefined : status })
              }
            />
          ))}
    </div>
  );
}

function CountButton({
  text,
  pressed,
  onClick,
}: {
  text: string;
  pressed: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        "rounded-full border px-2.5 py-0.5 text-xs outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
        pressed ? "border-primary bg-primary text-primary-foreground" : "bg-card hover:bg-muted",
      )}
    >
      {text}
    </button>
  );
}

/** A mentor's own workload, and how fast they answer (P1). */
export function WorkloadSummary() {
  const counts = useTicketCounts("assigned");
  const workload: Counts["workload"] | undefined = counts.data?.workload;
  if (!workload) return null;
  const minutes = workload.average_first_response_minutes;
  return (
    <p className="rounded-xl border bg-card px-4 py-3 text-sm">
      <span className="font-medium">Your workload: </span>
      {workload.active} active · {workload.resolved_last_30_days} resolved in the last 30 days
      {" · "}
      {minutes === null
        ? "no first responses in the last 30 days"
        : `first response after ${formatMinutes(minutes)} on average`}
    </p>
  );
}

export function formatMinutes(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours < 24) return rest ? `${hours} h ${rest} min` : `${hours} h`;
  const days = Math.floor(hours / 24);
  return `${days} d ${hours % 24} h`;
}

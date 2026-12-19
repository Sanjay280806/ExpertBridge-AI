"use client";

import { CircleCheck } from "lucide-react";
import Link from "next/link";

import { EmptyState, ErrorState, LoadingRows } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Section } from "@/features/dashboard/section";
import { PRIORITY_LABEL } from "@/features/tickets/ticket-list";

import { useApplySuggestion, useTicketSuggestions } from "./queries";

/**
 * Tickets that may be better off with another mentor (slice 7.4). Nothing moves by itself. On the
 * mentor queue it is left out while there is nothing to suggest.
 */
export function TicketSuggestions({ hideWhenEmpty = false }: { hideWhenEmpty?: boolean }) {
  const suggestions = useTicketSuggestions();
  const apply = useApplySuggestion();
  const items = suggestions.data;
  if (hideWhenEmpty && !items?.length) return null;
  return (
    <Section
      title="Suggested reassignments"
      count={items?.length}
      description="Tickets that wait too long or whose mentor is away. The same rules as for new tickets choose the mentor, who then accepts or declines."
    >
      {suggestions.isPending && <LoadingRows rows={2} />}
      {suggestions.isError && (
        <ErrorState error={suggestions.error} onRetry={() => suggestions.refetch()} />
      )}
      {apply.error && (
        <div className="mb-3">
          <ErrorState error={apply.error} />
        </div>
      )}
      {items?.length === 0 && (
        <EmptyState icon={CircleCheck} title="No suggestions">
          No ticket waits too long, or no other mentor fits one that does.
        </EmptyState>
      )}
      {!!items?.length && (
        <ul className="divide-y rounded-xl border bg-card">
          {items.map((item) => (
            <li key={item.ticket_id} className="flex flex-wrap items-center gap-3 px-4 py-3">
              <div className="min-w-0 flex-1 text-sm">
                <p className="flex flex-wrap items-center gap-2 font-medium">
                  {item.can_open ? (
                    <Link
                      href={`/tickets/${item.ticket_id}`}
                      className="text-primary underline-offset-4 hover:underline"
                    >
                      {item.ticket_number}
                    </Link>
                  ) : (
                    item.ticket_number
                  )}
                  <Badge variant={item.priority === "urgent" ? "destructive" : "outline"}>
                    {PRIORITY_LABEL[item.priority]}
                  </Badge>
                  {item.category && (
                    <span className="font-normal text-muted-foreground">{item.category}</span>
                  )}
                </p>
                <p className="text-muted-foreground">{item.reason}</p>
              </div>
              <Button
                size="sm"
                variant="outline"
                disabled={apply.isPending}
                aria-label={`Give ${item.ticket_number} to ${item.suggested_mentor.name}`}
                onClick={() => apply.mutate(item)}
              >
                Give to {item.suggested_mentor.name}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
